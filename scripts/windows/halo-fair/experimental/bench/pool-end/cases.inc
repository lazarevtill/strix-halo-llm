// Synthetic CPU input-fill comparison. Driver, ABI shims and the two real excerpts are supplied by stage.py.
using HostClock = chrono::steady_clock;
static long long utc_us() {
    return chrono::duration_cast<chrono::microseconds>(chrono::system_clock::now().time_since_epoch()).count();
}

static void prepare(MockIdx &idx, Batch &u, int n, int workers, int queries, int layout) {
    // 0 dense. 1 affine permutation with dropped cells, shifted origin and idle gaps.
    // 2 shuffled eight-way position ties ordered by cell. 3 copied physical prefix.
    const int stride=1048576;
    const int take=queries/workers;
    GGML_ASSERT(queries%workers==0 && n<=stride && n>=take);
    for(int s=0;s<4;++s) {
        auto &sp=idx.positions[s];
        const int length=s<workers?n:std::min(n,8193);
        for(int i=0;i<length;++i) {
            if(layout==1 && i>0 && i<length-take && (i%29==1 || (i/17)%13==8)) continue;
            const int pos=layout==2?i/8:(i+(layout==1?11:0));
            const int stream=(layout==3 && i<length/2)?0:s;
            const uint32_t id=stream*stride + (layout==1||layout==2?
                (((i/8)*37)%(stride/8))*8+i%8:i);
            sp.emplace_hint(sp.end(),pos,id);
        }
    }
    // Query sequence order deliberately differs from pool order.
    for(int s=workers-1;s>=0;--s) {
        auto &sp=idx.positions[s];
        auto i=sp.end(); std::advance(i,-take);
        for(;i!=sp.end();++i) u.add(*i,{s});
    }
    GGML_ASSERT(u.n_tokens==uint32_t(queries) && u.n_seqs_unq==uint32_t(workers));
}

// Independent mask oracle. Group cells directly, allowing holes and ties. Never use real sq.pools.
template<class T> static void oracle(const MockIdx &idx,const Batch &u,const Out &o,bool order) {
    array<vector<pair<int32_t,uint32_t>>,4> ends;
    size_t offset[4]{}, total=0;
    for(unsigned s=0;s<4;++s) {
        offset[s]=total;
        if(find(u.seq_id_unq.begin(),u.seq_id_unq.end(),int(s))==u.seq_id_unq.end()) continue;
        const auto &sp=idx.positions[s];
        int i=0,start=sp.begin()->first;
        for(auto cell:sp) {
            if(order){ if(++i%4==0) ends[s].push_back(cell); }
            else {
                int lane=(cell.first-start)%4;
                if(!lane)i=0;
                i=(i==lane)?i+1:-1;
                if(i==4)ends[s].push_back(cell);
            }
        }
        total+=ends[s].size();
    }
    const size_t cols=((total+64)/64)*64;
    GGML_ASSERT(o.mask.ne[0]==int64_t(cols) && o.mask.ne[1]==u.n_tokens && o.mask.type==sizeof(T));
    vector<T> row(cols);
    for(unsigned j=0;j<u.n_tokens;++j) {
        const int s=u.seq_id[j][0];
        size_t live=0;
        const auto last=make_pair(u.pos[j],order?u.info.idxs[0][j]:UINT32_MAX);
        for(auto e:ends[s]){ if(e>last) break; ++live; }
        fill(row.begin(),row.end(),llama_cast<T>(-INFINITY));
        fill_n(row.begin()+offset[s],live,llama_cast<T>(0));
        GGML_ASSERT(!memcmp(o.mask.bytes.data()+j*cols*sizeof(T),row.data(),cols*sizeof(T)));
    }
}

struct Span {long long start,stop; double ns;};
template<class D> __declspec(noinline) static Span measure_fill(D &d,const Batch &u,Out &out,int reps) {
    auto start=utc_us(); auto t=HostClock::now();
    for(int j=0;j<reps;++j)d.fill(u,out);
    auto dur=chrono::duration<double,nano>(HostClock::now()-t).count();
    auto stop=utc_us();
    GGML_ASSERT(dur>0 && stop>=start);
    return {start,stop,dur/reps};
}

static void one(int n,int workers,int queries,int layout,bool timeit,bool extras=false) {
    MockIdx idx{4194304,1}; Batch u;
    prepare(idx,u,n,workers,queries,layout);
    const bool order=layout==2;
    A a(idx,4,order); B b(idx,4,order);
    a.setup(u); b.setup(u); a.begin(u); b.begin(u);
    const int f=extras?2:13; // F32+extra outputs only for small controls, F16 only in timings.
    auto x=a.out(u,f), y=b.out(u,f);
    a.fill(u,x); b.fill(u,y); x.compare(y);
    if(extras)oracle<float>(idx,u,y,order); else oracle<ggml_fp16_t>(idx,u,y,order);
    auto &sa=a.ctx.kpool_cur(); auto &sb=b.ctx.kpool_cur();
    GGML_ASSERT(sa.compact==sb.compact && sa.n_pool_ub==sb.n_pool_ub &&
                sa.n_new==sb.n_new && sa.n_new_g==sb.n_new_g);
    if(!timeit)return;
    const int repeat=std::max(1,int(4194304ull/(uint64_t(x.mask.ne[0])*(20+2*queries))));
    for(int row=0;row<8;++row) {
        Span ax,bx;
        if(row%2) { bx=measure_fill(b,u,y,repeat); ax=measure_fill(a,u,x,repeat); }
        else { ax=measure_fill(a,u,x,repeat); bx=measure_fill(b,u,y,repeat); }
        x.compare(y);
        printf("BI,%u,%d,%d,%d,%d,%u,%u,%u,%u,%d,%d,%s,%lld,%lld,%lld,%lld,%.3f,%.3f\n",
               opt::kpool_compact_limit(),n,workers,queries,layout,sa.n_pool_ub,
               unsigned(x.mask.ne[0]),sa.n_new,unsigned(sa.compact),row,repeat,
               row%2?"BA":"AB",ax.start,ax.stop,bx.start,bx.stop,ax.ns,bx.ns);
    }
    fflush(stdout);
}

int main(int argc,char**argv)try {
    if(argc!=2)return 2;
    const string mode=argv[1]; const bool bench=mode=="bench";
    if(!bench && mode!="check")return 2;
    const auto limit=opt::kpool_compact_limit();
    GGML_ASSERT(limit==ref0::kpool_compact_limit() && (limit==0 || limit==16 || limit==80));
    if(bench) GGML_ASSERT(limit>0);
    int count=0;
    if(!bench) {
        for(int workers:{1,2,4})for(int n:{1,3,4,7,8,251,252,255,256,257,1039})
        for(int layout:{0,1,2,3})for(bool extra:{false,true}) {
            one(n,workers,workers,layout,false,extra); ++count;
            if(n>=256/workers){one(n,workers,256,layout,false,extra);++count;}
        }
    }
    for(int workers:{1,2,4})for(int n:{8192,135094,1048576})
    for(int q:{workers,256})for(int layout:{0,1,2,3}) {
        if(layout==3 && workers==1)continue;
        one(n,workers,q,layout,bench);++count;
    }
    printf("PASS,%s,%u,%d\n",mode.c_str(),limit,count);
    return 0;
} catch(const exception&e){fprintf(stderr,"FAIL %s\n",e.what());return 1;}
