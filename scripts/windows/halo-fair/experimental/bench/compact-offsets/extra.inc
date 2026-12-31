// Additional scenarios use fresh counters and preserve the original randomized totals.
static unsigned threshold_checks() {
    auto original = counts;
    counts = {};
    unsigned tests = 0;
    for (bool order : {false,true}) for (int variant : {0,1,2}) for (bool full : {false,true}) {
        // 0 = one owner, 1 = shared representative in two owners, 2 = separate physical streams
        MockIdx idx{4096,variant==2 ? 4u : 1u};
        A a(idx,4,order);
        B b(idx,4,order);
        auto cell = [&](int j) -> uint32_t {
            if (!full) return (uint32_t)j;
            // Occupy all 64 low representatives so even a small padding tail forces scan_reps.
            return j%4==3 ? (uint32_t)(j/4) : (uint32_t)(j+512);
        };
        const int s = variant==2 ? 2 : 0;
        const auto owners = variant==1 ? vector<int>{1,0} : vector<int>{s};
        for (int j=0; j<384; ++j) {
            for (int owner : owners) idx.positions[owner].emplace(j,cell(j));
        }
        auto add = [&](Batch &u,int j) { u.add({j,cell(j)},owners); };
        auto audit = [&](const Batch &u,unsigned n,bool reuse,bool wrap,int flags) {
            verify(a,b,u,flags,reuse,false,wrap);
            const auto &x = a.ctx.kpool_cur();
            const auto &y = b.ctx.kpool_cur();
            GGML_ASSERT(x.n_new==n && y.n_new==n);
            GGML_ASSERT(y.marks.size()==80 && y.compact==(opt::kpool_compact_enabled() && n<=80));
#ifndef REPLAY_ONLY
            GGML_ASSERT(x.marks.size()==16 && x.compact==(opt::kpool_compact_enabled() && n<=16));
#endif
            if (!reuse && y.compact) GGML_ASSERT(y.is_new.empty() && y.rep_gen.empty());
            if (!y.compact) GGML_ASSERT(y.is_new.size()==y.n_pool_real && y.rep_gen.size()==4096u*idx.streams);
            ++tests;
        };
        // Cross both limits in one retained context, including generation wrap after the dense path.
        bool reuse=false;
        for (int n : {81,80,79,17,16,15,63,64,65,96,80,81}) {
            Batch u;
            for (int j=n-1;j>=0;--j) add(u,4*j+3);
            audit(u,n,reuse,n==80,tests%16);
            reuse=true;
        }
        for (int n : {79,80,81}) {
            // Exactly 256 distinct positions with 79/80/81 unique pools, in non-layout order.
            Batch irregular;
            for (int j=n-1;j>=0;--j) add(irregular,4*j+3);
            for (int j=0; irregular.n_tokens<256; ++j) {
                GGML_ASSERT(j<n*4);
                if (j%4!=3) add(irregular,j);
            }
            audit(irregular,n,false,false,0);
            audit(irregular,n,true,false,13);

            // Admit exactly n full pools and exercise the representative-padding fallback.
            Batch aligned;
            for (int j=0;j<4*n;++j) add(aligned,j);
            audit(aligned,n,false,false,1);
            GGML_ASSERT(b.ctx.kpool_cur().n_new_g>n);

            // Only a suffix is stale. The last token shares a rep with the stale pass.
            Batch suffix;
            add(suffix,383);
            a.mem.mem_idx_stale[s]=b.mem.mem_idx_stale[s]=4*(96-n);
            audit(suffix,n,false,false,3);
        }
        for (int offset : {0,1,2,3}) {
            Batch shifted;
            for (int j=offset;j<256+offset;++j) add(shifted,j);
            audit(shifted,offset ? 65 : 64,false,false,13);
        }
    }
    GGML_ASSERT(tests==336 && counts.cases==tests && counts.dense>0);
    GGML_ASSERT(opt::kpool_compact_enabled() ? counts.compact>0 : !counts.compact);
    counts=original;
    return tests;
}
