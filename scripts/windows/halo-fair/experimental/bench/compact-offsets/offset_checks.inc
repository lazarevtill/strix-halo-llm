// Verify the actual representative row, not only its count. Each active slot uses a distinct range.
// Check both 1 token per slot and a mixed ubatch containing one long prompt and other singletons.
static unsigned offset_checks() {
    unsigned checks = 0;
    for (bool order : {false,true}) for (uint32_t streams : {1u,4u}) {
        for (int w : {1,2,3,4}) for (int skew : {0,1}) {
            if (w==1 && skew) continue;
            for (int offset=0; offset<4; ++offset) for (bool mixed : {false,true}) {
                MockIdx idx{8192,streams};
                A a(idx,4,order);
                B b(idx,4,order);
                Batch u;
                vector<int64_t> expected;
                array<int,4> size={};
                for (int s=0;s<w;++s) {
                    const int len = 1016 + (offset+s*skew)%4;
                    const int n = mixed && s==0 ? 257-w : 1;
                    size[s]=n;
                    const uint32_t base = streams==1 ? 2048u*s : 0;
                    for (int j=0;j<len;++j) idx.positions[s].emplace_hint(idx.positions[s].end(), j,base+j);
                    // A pool is marked if it is complete and overlaps the submitted suffix.
                    for (int j=3;j<len;j+=4) {
                        if (j>=len-n) expected.push_back(int64_t(streams==1 ? base : idx.capacity*s)+j);
                    }
                }
                // Reverse submission order to make relying on encounter order observable.
                for (int s=w-1;s>=0;--s) {
                    auto it=idx.positions[s].end();
                    std::advance(it,-size[s]);
                    for (;it!=idx.positions[s].end();++it) u.add(*it,{s});
                }
                GGML_ASSERT(u.n_tokens==(mixed ? 256u : unsigned(w)));
                if (!skew && !offset) GGML_ASSERT(expected.size()==(mixed ? size_t(63+w) : size_t(w)));
                if (!skew && offset && !mixed) GGML_ASSERT(expected.empty());
                for (bool reuse : {false,true}) {
                    a.setup(u,reuse); b.setup(u,reuse);
                    a.begin(u); b.begin(u);
                    const auto &x=a.ctx.kpool_cur();
                    const auto &y=b.ctx.kpool_cur();
                    GGML_ASSERT(x.n_new==expected.size() && y.n_new==x.n_new);
                    GGML_ASSERT(y.n_pool_real==unsigned(254*w) && y.n_pool_ub==y.n_pool_real);
                    GGML_ASSERT(y.n_new_g==u.n_tokens/4+w && x.n_new_g==y.n_new_g);
                    GGML_ASSERT(y.compact==opt::kpool_compact_enabled());
                    auto l=a.out(u,reuse?13:0), r=b.out(u,reuse?13:0);
                    a.fill(u,l); b.fill(u,r); l.compare(r);
                    const auto *rep=(const int64_t*) r.nrep.data;
                    const auto *cells=(const int32_t*) r.nidx.data;
                    set<int64_t> unique;
                    for (unsigned j=0;j<y.n_new_g;++j) {
                        GGML_ASSERT(rep[j]>=0 && rep[j]<int64_t(idx.capacity)*streams);
                        GGML_ASSERT(unique.insert(rep[j]).second);
                        if (j<y.n_new) {
                            GGML_ASSERT(rep[j]==expected[j]);
                            for (int k=0;k<4;++k) GGML_ASSERT(cells[4*j+k]==expected[j]-3+k);
                        } else {
                            // All complete physical representatives in this fixture have residue 3.
                            GGML_ASSERT(rep[j]%4!=3);
                            for (int k=0;k<4;++k) GGML_ASSERT(cells[4*j+k]==rep[j]);
                        }
                    }
                    ++checks;
                }
            }
        }
    }
    GGML_ASSERT(checks==448);
    return checks;
}
