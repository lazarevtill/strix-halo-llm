// Uses the compact experiment's Driver, Batch, Out, MockIdx and check().
template<class T>
static void mask_oracle(const Batch & u, const Out & o, const array<int,4> & lengths) {
    const auto & m = o.mask;
    const size_t cols = size_t(m.ne[0]);
    GGML_ASSERT(cols >= 64 && cols % 64 == 0 && m.ne[1] == u.n_tokens);
    GGML_ASSERT(m.type == sizeof(T));
    size_t offset[4] = {};
    size_t real = 0;
    for (int s = 0; s < 4; ++s) {
        offset[s] = real;
        real += size_t(lengths[s] / 4);
    }
    GGML_ASSERT(cols == ((real + 64) / 64) * 64);
    for (size_t i = 0; i < u.n_tokens; ++i) {
        const int s = u.seq_id[i][0];
        const size_t n = size_t((u.pos[i] + 1) / 4);
        for (size_t j = 0; j < cols; ++j) {
            const bool visible = j >= offset[s] && j < offset[s] + n;
            const T expect = llama_cast<T>(visible ? 0.0f : -INFINITY);
            GGML_ASSERT(memcmp(m.bytes.data() + (i * cols + j) * sizeof(T), &expect, sizeof(T)) == 0);
        }
    }
}

static void mask_bounds() {
    const array<int,4> lengths[] = {
        {1,1,1,1}, {3,2,1,3}, {4,1,3,4}, {3,8,4,1}, {1,4,5,12},
        {252,1,1,1}, {256,1,1,1}, {260,1,1,1}, {68,64,64,63}, {513,4,255,8}
    };
    int cases = 0;
    for (const auto & lens : lengths) for (uint32_t streams : {1u,4u}) for (bool order : {false,true}) {
        MockIdx idx{4096,streams};
        Batch u;
        // Visit sequences out of order. The physical pool intervals use sequence ID order.
        for (int s : {3,0,2,1}) {
            const uint32_t start = streams == 1 ? uint32_t(1024*s) : 0u;
            auto & p = idx.positions[s];
            for (int j = 0; j < lens[s]; ++j) {
                p.emplace_hint(p.end(),j,start+j);
                if (j == 0 || j == 2 || j == 3 || j == 4 || j + 1 == lens[s]) {
                    u.add({j,start+j},{s});
                }
            }
        }
        A a(idx,4,order);
        B b(idx,4,order);
        a.setup(u); b.setup(u);
        a.begin(u); b.begin(u);
        for (int flags : {0,1,14,15}) {
            auto x = a.out(u,flags), y = b.out(u,flags);
            a.fill(u,x); b.fill(u,y); x.compare(y);
            if (flags & 1) mask_oracle<ggml_fp16_t>(u,y,lens);
            else mask_oracle<float>(u,y,lens);
            ++cases;
        }
    }
    printf("PASS mask_bounds=%d compact=%d\n",cases,int(opt::kpool_compact_enabled()));
}

#ifndef REPLAY_ONLY
template<class T>
__declspec(noinline) static double mask_measure(T & d, const Batch & u, Out & o, bool step, int repeat, bool retained) {
    if (retained) {
        // A second ubatch reuses the same context in the real apply path.
        const auto t = chrono::steady_clock::now();
        for (int j = 0; j < repeat; ++j) { d.begin(u); d.fill(u,o); }
        return chrono::duration<double,micro>(chrono::steady_clock::now() - t).count()/repeat;
    }
    if (step) return d.measure(u,o,repeat);
    const auto t = chrono::steady_clock::now();
    for (int j = 0; j < repeat; ++j) d.fill(u,o);
    return chrono::duration<double,micro>(chrono::steady_clock::now() - t).count()/repeat;
}

static void mask_bench(int workers, int total_capacity, int batch, bool retained, int residue, bool mixed) {
    constexpr uint32_t stream_size = 4194304;
    MockIdx idx{stream_size,1};
    Batch u;
    GGML_ASSERT(residue>=0 && residue<4 && (total_capacity/workers)%4==0);
    const int len = total_capacity / workers - 4 + residue;
    unsigned expected_marks = 0;
    for (int s = 0; s < workers; ++s) {
        const int n = mixed ? (s ? 1 : 257-workers) : batch / workers + (s < batch % workers);
        expected_marks += len/4 - (len-n)/4;
        const uint32_t offset = uint32_t(s) * (stream_size / 4);
        GGML_ASSERT(len >= n && n > 0 && len < int(stream_size/4));
        auto & p = idx.positions[s];
        for (int j = 0; j < len; ++j) {
            p.emplace_hint(p.end(),j,offset+j);
            if (j >= len - n) {
                u.add({j,offset+j},{s});
            }
        }
    }
    GGML_ASSERT(u.n_tokens == batch && u.n_seqs_unq == workers);
    A a(idx,4,false);
    B b(idx,4,false);
    a.setup(u); b.setup(u);
    a.begin(u); b.begin(u);
    // F16 pooled mask, selected rows computed separately, no auxiliary positions.
    auto x = a.out(u,13), y = b.out(u,13);
    a.fill(u,x); b.fill(u,y); x.compare(y);
    const size_t output = size_t(x.mask.ne[0]) * batch * 2;
    const int repeat = batch >= 64 ? 1 : 4;
    const auto & x0 = a.ctx.kpool_cur();
    const auto & y0 = b.ctx.kpool_cur();
    GGML_ASSERT(x0.n_new==y0.n_new && x0.n_new_g==y0.n_new_g && x0.n_new_g>=x0.n_new);
    GGML_ASSERT(x0.n_new==expected_marks && x0.n_new_g==unsigned(batch/4+workers));
    if (batch>=64) {
        if (mixed && residue==0) GGML_ASSERT(expected_marks==unsigned(63+workers));
        if (!mixed) GGML_ASSERT(expected_marks==(batch==255 && residue==3 ? 63u : 64u));
        GGML_ASSERT(!x0.compact && x0.rep_gen.size()==stream_size && x0.is_new.size()==x0.n_pool_real);
    } else {
        GGML_ASSERT(x0.compact && x0.n_new==(residue==0 ? unsigned(workers) : 0u));
    }
    GGML_ASSERT(y0.compact && y0.rep_gen.empty() && y0.is_new.empty());
    if (retained) { a.setup(u,true); b.setup(u,true); }
    for (bool step : {false,true}) {
        if (retained && !step) continue;
        // Warm up the exact path, including state construction for the second phase.
        mask_measure(a,u,x,step,1,retained);
        mask_measure(b,u,y,step,1,retained);
        x.compare(y);
        for (int pair = 0; pair < 8; ++pair) {
            // Fully cross arm order and output address over each block of four pairs.
            auto & oa = (pair & 2) ? y : x;
            auto & ob = (pair & 2) ? x : y;
            double control, candidate;
            if ((pair & 1) == 0) {
                control = mask_measure(a,u,oa,step,repeat,retained);
                candidate = mask_measure(b,u,ob,step,repeat,retained);
            } else {
                candidate = mask_measure(b,u,ob,step,repeat,retained);
                control = mask_measure(a,u,oa,step,repeat,retained);
            }
            x.compare(y);
            printf("M,%s,%d,%d,%d,%lld,%zu,%zu,%d,%d,%.3f,%.3f\n",
                   retained ? "reuse" : step ? "step" : "fill",workers,len,batch,(long long)x.mask.ne[0],
                   output,size_t(0),pair,repeat,control,candidate);
            fflush(stdout);
        }
    }
}
#endif

int main(int argc,char ** argv) try {
    GGML_ASSERT(argc == 2);
    const string mode = argv[1];
    if (mode == "check" || mode == "off") {
        GGML_ASSERT(opt::kpool_compact_enabled() == (mode == "check"));
        check();
    } else if (mode == "bounds") {
        mask_bounds();
#ifndef REPLAY_ONLY
    } else {
        GGML_ASSERT(opt::kpool_compact_enabled());
        // The plain modes end at a complete pool. Optional suffix selects the tail length.
        string kind=mode;
        int residue=0;
        if (kind.size()>3 && kind.substr(kind.size()-3,2)=="-r") {
            residue=kind.back()-'0';
            GGML_ASSERT(residue>0 && residue<4);
            kind.resize(kind.size()-3);
        }
        const bool retained=kind.size()>6 && kind.substr(kind.size()-6)=="-reuse";
        if (retained) kind.resize(kind.size()-6);
        const bool prefill=kind=="prefill";
        GGML_ASSERT(prefill || kind=="decode" || kind=="mixed");
        if (kind=="mixed") {
            for (int w : {2,4}) mask_bench(w,1048576,256,retained,residue,true);
        } else {
            mask_bench(1,prefill ? 131072 : 8192,prefill ? 256 : 1,retained,residue,false);
            for (int w : {1,2,4}) mask_bench(w,1048576,prefill ? 256 : w,retained,residue,false);
            if (prefill) mask_bench(4,1048576,255,retained,residue,false);
        }
#else
    } else {
        throw runtime_error("unknown or disabled mode");
#endif
    }
    return 0;
} catch (const exception & e) {
    fprintf(stderr,"%s\n",e.what());
    return 1;
}
