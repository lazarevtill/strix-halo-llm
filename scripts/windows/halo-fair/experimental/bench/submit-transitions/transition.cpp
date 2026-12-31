#include "ggml.h"
#include "ggml-alloc.h"
#include "ggml-backend.h"
#include "ggml-vulkan.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

using clk = std::chrono::steady_clock;
static long long utc() {
    return std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::system_clock::now().time_since_epoch()).count();
}
static void need(bool ok, const char * label) {
    if (!ok) { std::fprintf(stderr,"TRANSITION_ERROR %s\n",label); std::exit(2); }
}
static constexpr int K=2048, layers=160, step=17;
struct graph {
    int width;
    ggml_context * ctx;
    ggml_cgraph * g;
    ggml_gallocr_t a;
    ggml_backend_t b;
    ggml_tensor * x;
    ggml_tensor * y;
    std::vector<float> data;
    graph(ggml_backend_t vk, int n):width(n),b(vk),data(K*n) {
        ctx=ggml_init({8*1024*1024,nullptr,true});
        need(ctx!=nullptr,"context");
        g=ggml_new_graph_custom(ctx,512,false);
        ggml_tensor * w=ggml_new_tensor_2d(ctx,GGML_TYPE_F16,K,K);
        x=ggml_new_tensor_2d(ctx,GGML_TYPE_F32,K,width);
        ggml_set_input(x);
        // A leaf may be reused after its last consumer. Keep it live across timed invocations.
        ggml_set_output(x);
        ggml_set_input(w);
        y=x;
        for (int i=0;i<layers;++i) y=ggml_mul_mat(ctx,w,y);
        ggml_set_output(y);
        ggml_build_forward_expand(g,y);
        need(ggml_graph_n_nodes(g)==layers,"unexpected node count");
        a=ggml_gallocr_new(ggml_backend_get_default_buffer_type(b));
        need(a && ggml_gallocr_alloc_graph(a,g),"graph allocation");
        need(ggml_gallocr_get_buffer_size(a,0)<(48ull<<20),"large allocation");
        // An exactly representable row permutation lets every output be checked without a CPU GEMM.
        std::vector<ggml_fp16_t> matrix(K*K,0);
        for (int i=0;i<K;++i) matrix[i*K+(i+step)%K]=ggml_fp32_to_fp16(1.f);
        ggml_backend_tensor_set(w,matrix.data(),0,ggml_nbytes(w));
    }
    static float value(int i, int j, int seed) {
        return float((i*37+j*59+seed*31)%2048-1024)/1024;
    }
    void fill(int seed) {
        for (int j=0;j<width;++j) for (int i=0;i<K;++i) data[j*K+i]=value(i,j,seed);
        ggml_backend_tensor_set(x,data.data(),0,ggml_nbytes(x));
    }
    long long run() {
        auto begin=clk::now();
        need(ggml_backend_graph_compute(b,g)==GGML_STATUS_SUCCESS,"compute");
        return std::chrono::duration_cast<std::chrono::nanoseconds>(clk::now()-begin).count();
    }
    void verify(int seed) {
        ggml_backend_tensor_get(x,data.data(),0,ggml_nbytes(x));
        for (int j=0;j<width;++j) for (int i=0;i<K;++i)
            need(data[j*K+i]==value(i,j,seed),"changed input");
        ggml_backend_tensor_get(y,data.data(),0,ggml_nbytes(y));
        for (int j=0;j<width;++j) for (int i=0;i<K;++i)
            need(data[j*K+i]==value((i+layers*step)%K,j,seed),"wrong result");
    }
    ~graph() { ggml_gallocr_free(a); ggml_free(ctx); }
};
static void check(ggml_backend_t b, int n, int m, bool perf) {
    graph small(b,n),large(b,m);
    for (int s=1;s<=3;s++) {
        small.fill(s); large.fill(10+s);
        small.run(); small.verify(s);
        large.run(); large.verify(10+s);
    }
    small.run(); small.verify(3);
    large.run(); large.verify(13);
    std::printf("VERIFIED %d %d %lld\n",n,m,4LL*K*(n+m));
    if (!perf) return;
    small.fill(8); large.fill(18);
    std::vector<long long> durations;
    durations.reserve(100000);
    long long begin=utc();
    auto started=clk::now();
    do {
        durations.push_back(small.run());
        durations.push_back(large.run());
        need(durations.size()<100000,"timing overrun");
    } while (clk::now()-started<std::chrono::milliseconds(7500));
    long long end=utc();
    small.verify(8); large.verify(18);
    std::printf("WINDOW %d %d %lld %lld %zu\n",n,m,begin,end,durations.size()/2);
    for (size_t i=0;i<durations.size();i+=2) std::printf("PAIR %lld %lld\n",durations[i],durations[i+1]);
}
int main(int argc,char**argv) {
    need(argc==4,"usage");
    bool perf=std::strcmp(argv[1],"perf")==0;
    need(perf || std::strcmp(argv[1],"test")==0,"mode");
    int n=std::atoi(argv[2]),m=std::atoi(argv[3]);
    need((n==1||n==2||n==4||n==256) && (m==1||m==64||m==256),"shape");
    auto b=ggml_backend_vk_init(0);
    need(b!=nullptr && !std::strcmp(ggml_backend_name(b),"Vulkan0"),"device");
    check(b,n,m,perf);
    ggml_backend_free(b);
    std::puts("COMPLETE");
    return 0;
}
