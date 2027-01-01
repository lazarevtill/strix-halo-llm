// Synthetic rotary embeddings. Compare two device outputs before any residual amplification.
#include "ggml.h"
#include "ggml-alloc.h"
#include "ggml-backend.h"
#include "ggml-cpu.h"
#include "ggml-vulkan.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

static void require(bool ok, const char *what) {
    if (!ok) { std::fprintf(stderr, "ROT_FAIL %s\n", what); std::exit(2); }
}
static float fill(uint32_t &state) {
    state = state * 1664525u + 1013904223u;
    return (int(state >> 16) - 32768) / 16384.0f;
}
struct probe {
    ggml_backend_t dev;
    ggml_context *ctx;
    ggml_cgraph *graph;
    ggml_backend_buffer_t memory;
    ggml_tensor *left, *right, *pos;
    int d, n, mode, dim;
    static constexpr int heads = 16;
    static constexpr int positions[] = {100, 32768, 1048000, 100};
    std::vector<int32_t> p;
    std::vector<float> a,b;
    probe(ggml_backend_t device,int width,int t,int kind,int rot,bool both):
        dev(device),d(width),n(t),mode(kind),dim(rot),p(t*(kind>=8?4:1)),a(width*heads*t),b(a.size()) {
        ctx=ggml_init({4*1024*1024,nullptr,true});
        require(ctx!=nullptr,"context");
        graph=ggml_new_graph(ctx);
        auto *x=ggml_new_tensor_3d(ctx,GGML_TYPE_F32,d,heads,n);
        auto *w=ggml_new_tensor_1d(ctx,GGML_TYPE_F32,d);
        pos=ggml_new_tensor_1d(ctx,GGML_TYPE_I32,p.size());
        auto *ids=ggml_new_tensor_2d(ctx,GGML_TYPE_I32,heads,n);
        for(auto *v : {x,w,pos,ids}) ggml_set_input(v);
        auto rotate=[&](bool block) {
            auto *y=ggml_mul(ctx,ggml_rms_norm(ctx,x,1e-6f),w);
            if(block) y=ggml_get_rows(ctx,y,ids);
            if(mode==GGML_ROPE_TYPE_MROPE||mode==GGML_ROPE_TYPE_IMROPE) {
                int sections[4]={dim/6+1,dim/6+1,dim/2-2*(dim/6+1),0};
                return ggml_rope_multi(ctx,y,pos,nullptr,dim,sections,mode,0,1e7f,1.0f,0.0f,1.0f,32.0f,1.0f);
            }
            return ggml_rope_ext(ctx,y,pos,nullptr,dim,mode,0,1e7f,1.0f,0.0f,1.0f,32.0f,1.0f);
        };
        left=rotate(false);
        ggml_set_output(left);
        ggml_build_forward_expand(graph,left);
        right=nullptr;
        if(both) {
            right=rotate(true);
            ggml_set_output(right);
            ggml_build_forward_expand(graph,right);
        }
        for(int i=0;i<ggml_graph_n_nodes(graph);++i)
            require(ggml_backend_supports_op(dev,ggml_graph_node(graph,i)),"support");
        memory=ggml_backend_alloc_ctx_tensors(ctx,dev);
        require(memory && ggml_backend_buffer_get_size(memory)<64ull*1024*1024,"allocation");
        uint32_t seed=91311u+uint32_t(n+d);
        std::vector<float> data(a.size()),weights(d);
        for(auto &xval:data)xval=fill(seed);
        for(auto &weight:weights)weight=fill(seed);
        std::vector<int32_t> index(n*heads);
        for(int i=0;i<n*heads;++i)index[i]=i%heads;
        ggml_backend_tensor_set(x,data.data(),0,ggml_nbytes(x));
        ggml_backend_tensor_set(w,weights.data(),0,ggml_nbytes(w));
        ggml_backend_tensor_set(ids,index.data(),0,ggml_nbytes(ids));
    }
    ~probe(){ggml_backend_buffer_free(memory);ggml_free(ctx);}
    void position(int base) {
        for(size_t i=0;i<p.size();++i)p[i]=base+int(i%n)+int(i/n)*113;
        ggml_backend_tensor_set(pos,p.data(),0,ggml_nbytes(pos));
    }
    void run(){require(ggml_backend_graph_compute(dev,graph)==GGML_STATUS_SUCCESS,"compute");}
    void time_left() {
        position(1048000);
        for(int i=0;i<5;++i)run();
        ggml_backend_tensor_get(left,a.data(),0,a.size()*sizeof(float));
        using wall=std::chrono::system_clock;
        using timer=std::chrono::steady_clock;
        auto us=[](){return std::chrono::duration_cast<std::chrono::microseconds>(wall::now().time_since_epoch()).count();};
        int count=0;
        long long begin=us();
        auto start=timer::now();
        do{run();++count;}while(timer::now()-start<std::chrono::milliseconds(7400));
        long long ns=std::chrono::duration_cast<std::chrono::nanoseconds>(timer::now()-start).count();
        long long end=us();
        ggml_backend_tensor_get(left,b.data(),0,b.size()*sizeof(float));
        require(a==b && std::all_of(b.begin(),b.end(),[](float x){return std::isfinite(x);}),"warm output");
        std::printf("TIME %d %d %d %d %lld %lld %d %lld\n",mode,d,dim,n,begin,end,count,ns);
    }
    void proof(FILE *f) {
        std::vector<float> first;
        for(int j=0;j<4;++j) {
            position(positions[j]);
            run();
            ggml_backend_tensor_get(left,a.data(),0,a.size()*sizeof(float));
            ggml_backend_tensor_get(right,b.data(),0,b.size()*sizeof(float));
            size_t diff=0;float peak=0;
            for(size_t k=0;k<a.size();++k) {
                require(std::isfinite(a[k]) && std::isfinite(b[k]),"finite");
                if(std::memcmp(&a[k],&b[k],sizeof(float)))++diff;
                peak=std::max(peak,std::abs(a[k]-b[k]));
            }
            if(!j)first=a;
            else require((first==a)==(j==3),"position update");
            for(auto *v:{&a,&b})require(std::fwrite(v->data(),sizeof(float),v->size(),f)==v->size(),"capture");
            std::printf("ROT %d %d %d %d %d %zu %zu %.9g\n",mode,d,dim,n,j,a.size(),diff,double(peak));
        }
    }
};
int main(int argc,char **argv) {
    require(argc==3 && (!std::strcmp(argv[1],"cpu")||!std::strcmp(argv[1],"vulkan")||!std::strcmp(argv[1],"perf")),"arguments");
    bool cpu=!std::strcmp(argv[1],"cpu");
    auto dev=cpu?ggml_backend_cpu_init():ggml_backend_vk_init(0);
    require(dev && !std::strcmp(ggml_backend_name(dev),cpu?"CPU":"Vulkan0"),"backend");
    if(cpu)ggml_backend_cpu_set_n_threads(dev,1);
    if(!std::strcmp(argv[1],"perf")) {
        bool full=!std::strcmp(argv[2],"full");
        require(full||!std::strcmp(argv[2],"partial"),"suite");
        for(int n:{1,4,33})probe(dev,256,n,40,full?256:64,false).time_left();
        ggml_backend_free(dev);
        std::puts("COMPLETE");
        return 0;
    }
    FILE *f=std::fopen(argv[2],"wbx");
    require(f!=nullptr,"fresh file");
    for(int m:{0,2,8,40})for(int d:{64,128,256,512})for(int k:{d/4,d})for(int t:{1,4,33})
        probe(dev,d,t,m,k,true).proof(f);
    require(std::fclose(f)==0,"close");
    ggml_backend_free(dev);
    std::puts("COMPLETE");
}
