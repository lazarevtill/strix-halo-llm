
struct Totals{
    unsigned cases=0,compact=0,dense=0,wrap=0,reuse=0,dup=0,cancel=0,pad=0,full=0,b16=0,b17=0;
} counts;
void verify(A&a,B&b,const Batch&u,int flags,bool reuse=false,bool cancel=false,bool wrap=false){
    a.setup(u,reuse);b.setup(u,reuse);
    if(wrap){
        GGML_ASSERT(reuse);
        a.ctx.kpool_st->generation=b.ctx.kpool_st->generation=UINT32_MAX;
        ++counts.wrap;
    }
    a.begin(u);b.begin(u);
    auto &x=a.ctx.kpool_cur();auto &y=b.ctx.kpool_cur();
    GGML_ASSERT(x.n_new==y.n_new&&x.n_new_g==y.n_new_g&&x.n_pool_ub==y.n_pool_ub&&x.n_pool_real==y.n_pool_real);
    GGML_ASSERT(x.generation==y.generation);
    GGML_ASSERT(y.compact==(opt::kpool_compact_enabled()&&y.n_new<=16));
    ++counts.cases;counts.compact+=y.compact;counts.dense+=!y.compact;
    counts.reuse+=reuse;counts.b16+=x.n_new==16;counts.b17+=x.n_new==17;
    counts.dup+=*max_element(u.n_seq_id.begin(),u.n_seq_id.end())>1;
    counts.pad+=x.n_new<x.n_new_g;
    if(opt::kpool_compact_enabled()){
        bitset<64> occupied;
        for(const auto &sq:b.mem.kpool_layout_get().seqs){
            bitset<64> reps;
            for(uint32_t j:sq.pools){
                auto c=sq.cells[j+b.mem.ratio-1].second;
                if(c<64)reps.set(c);
            }
            GGML_ASSERT(reps==sq.first_reps);
            if(!sq.strm)occupied|=reps;
        }
        counts.full+=(occupied.all()&&x.n_new<x.n_new_g);
    }
    if(cancel){++counts.cancel;return;}
    auto m=a.out(u,flags),n=b.out(u,flags);
    a.fill(u,m);b.fill(u,n);m.compare(n);
    set<int64_t> emitted;
    const int64_t *p=(int64_t*)n.nrep.data;
    for(uint32_t j=0;j<y.n_new_g;++j){
        GGML_ASSERT(p[j]>=0&&p[j]<int64_t(b.mem.mem_idx->capacity)*b.mem.mem_idx->streams);
        GGML_ASSERT(emitted.insert(p[j]).second);
    }
    a.mem.mem_idx_stale.fill(INT32_MAX);b.mem.mem_idx_stale.fill(INT32_MAX);
}
void check(){
    mt19937 gen(12345);
    for(int r:{2,4,8})for(int streams:{1,4})for(bool order:{false,true}){
        MockIdx idx{2048,uint32_t(streams)};
        A a(idx,r,order);B b(idx,r,order);
        auto &P=idx.positions;
        auto mark=[&](int s,int p=0){a.mem.mem_idx_stale[s]=b.mem.mem_idx_stale[s]=min(a.mem.mem_idx_stale[s],p);};
        auto snapshot=P;
        for(int step=0;step<600;++step){
            int s=gen()%4,d=(s+1)%4,op=gen()%10;
            auto &pos=P[s];
            bool duplicate=false;
            if(op==0){swap(P[s],P[d]);mark(s);mark(d);}
            if(op==1){P[d]=P[s];mark(d);duplicate=streams==1&&!pos.empty();}
            if(op==2){snapshot=P;}
            if(op==3){P=snapshot;for(int j=0;j<4;++j)mark(j);}
            if(op==4){P[d].clear();mark(d);}
            if(op==5&&!pos.empty()){
                int cut=gen()%(pos.rbegin()->first+1);
                pos.erase(pos.lower_bound({cut,0}),pos.end());mark(s,cut);
            }
            if(op==6&&!pos.empty()){
                pos.erase(pos.begin());mark(s);
            }
            if(op==7&&!pos.empty()){
                Pos shifted;
                for(auto q:pos)shifted.emplace(q.first+1,q.second);
                pos.swap(shifted);mark(s);
            }
            if(!duplicate){
                if(pos.size()>100){pos.clear();mark(s);}
                int add=1+gen()%10;
                set<uint32_t> used;
                for(const auto&q:pos)used.insert(q.second);
                for(int k=0;k<add;++k){
                    uint32_t c;
                    do{c=(streams==1?512*s:0)+gen()%128;}while(used.count(c));
                    used.insert(c);
                    int p=pos.empty()?0:pos.rbegin()->first+1+int(gen()%13==0);
                    if(order&&k>0&&gen()%3==0)--p;
                    pos.emplace(p,c);
                }
            }
            Batch u;
            if(duplicate)u.add(*pos.rbegin(),{s,d});
            else for(int i=0;i<4;++i){
                int j=(s+i)%4;
                if(P[j].empty()||(i&&gen()%2))continue;
                auto it=P[j].rbegin();
                int n=1+gen()%8;
                while(it!=P[j].rend()&&n-->0)u.add(*it++,{j});
            }
            if(step%13==0)verify(a,b,u,step,false,true);
            verify(a,b,u,step);
            if(step%4==0)verify(a,b,u,step+1,true,false,step%20==0);
        }
    }
    for(int len:{1,17,64,68,257}){
        MockIdx idx{len<64?32u:512u,1};
        A a(idx,4,false);B b(idx,4,false);
        int hi=64;
        for(int k=0;k<len;++k)idx.positions[0].emplace(k,len==257?(k%4==3?k/4:hi++):k);
        Batch u;u.add(*idx.positions[0].rbegin(),{0});
        a.mem.mem_idx_stale[0]=b.mem.mem_idx_stale[0]=0;
        verify(a,b,u,0);verify(a,b,u,1);
    }
    GGML_ASSERT(counts.b16&&counts.b17&&(!opt::kpool_compact_enabled()||counts.full>0));
    printf("PASS mode=%d cases=%u compact=%u dense=%u wrap=%u reuse=%u dup=%u cancel=%u pad=%u full=%u b16=%u b17=%u\n",
            opt::kpool_compact_enabled(),counts.cases,counts.compact,counts.dense,counts.wrap,counts.reuse,counts.dup,
            counts.cancel,counts.pad,counts.full,counts.b16,counts.b17);
}
