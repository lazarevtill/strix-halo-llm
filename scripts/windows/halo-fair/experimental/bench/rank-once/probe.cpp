// Synthetic paired ungrouped row expansion. The independent CPU reference orders picks by value.
#include "ggml.h"
#include "ggml-vulkan.h"
#include "ggml-backend.h"
#include "ggml-alloc.h"
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <map>
#include <limits>
#include <vector>
#include <initializer_list>

using timer=std::chrono::steady_clock;
using bytes=std::vector<uint8_t>;
static void need(bool ok,const char *why){
    if(!ok){std::fprintf(stderr,"BJ_FAIL %s\n",why);std::exit(2);}
}
static long long now_us(){
    return std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}
struct shape {int keys,n,mode;};
static constexpr shape shapes[]={
    {8192,8,0},
    {8192,12,0},
    {8192,16,0},
    {8192,24,0},
    {8192,32,0},
    {33856,8,0},
    {33856,12,0},
    {33856,16,0},
    {33856,24,0},
    {33856,32,0},
    {262208,8,0},
    {524352,16,0},
    {524352,32,0},
    {1048640,16,0},
    {8192,16,4},
    {33856,256,4},
    {8192,16,3},
    {2112,1,0},
    {33792,1,0},
    {67584,2,0},
    {101376,3,0},
    {135104,4,0},
    {262208,1,0},
    {524352,2,0},
    {786496,3,0},
    {1048640,4,0},
    {33792,256,0},
    {8192,3,1},
    {8192,2,2},
    {8192,1,3},
    {8192,4,4},
    {8192,1,5},
    {8192,2,6},
    {8192,3,7},
    {1048641,1,8},
    {512,1,0},
    {8192,257,0},
    {8192,7,0},
    {8192,9,0},
    {8192,15,0},
    {8192,17,0},
    {8192,31,0},
    {8192,33,0},
    {8192,16,1},
    {8192,16,2},
    {8192,16,5},
    {8192,16,6},
    {8192,16,7},
    {1048641,8,8}
};
static constexpr int cap=4194304;

struct test {
    ggml_backend_t dev;
    ggml_context *ctx;
    ggml_backend_buffer_t alloc;
    ggml_cgraph *graph;
    ggml_tensor *base[4],*out[2];
    const int k,n,m,group,b,top,extras,width,off,pi,ps,pe,ms;
    std::vector<int32_t> ids,blocks,tail;
    std::vector<uint32_t> bits;
    bytes result,expected;
    test(ggml_backend_t dev0,shape sh):dev(dev0),k(sh.keys),n(sh.n),m(sh.mode),
        group(m==4?2:1),b(m==6?2:4),top(m==2?511:512),extras(m==7?2:3),
        width(m==5?2051:2304*group),off(m==1?1:0),
        pi(top+8*off),ps(k+8*off),pe(extras+8*off),ms(m==3?4:2),
        ids(n*pi),blocks(k*b),tail(n*pe),bits(n*ps),result(width*n*(4/group+ms)),expected(result.size()){
        ctx=ggml_init({4*1024*1024,nullptr,true});need(ctx!=nullptr,"context");
        graph=ggml_new_graph_custom(ctx,32,false);
        auto input=[&](int i,ggml_type type,int x,int y,int pitch,int offset){
            auto *v=base[i]=ggml_new_tensor_2d(ctx,type,pitch,y);
            ggml_set_input(v);
            return offset?ggml_view_2d(ctx,v,x,y,v->nb[1],4*offset):v;
        };
        ggml_tensor *src[]={input(0,GGML_TYPE_I32,top,n,pi,off),input(1,GGML_TYPE_F32,k,n,ps,off),
                            input(2,GGML_TYPE_I32,b,k,b,0),input(3,GGML_TYPE_I32,extras,n,pe,off)};
        for(int t:{0,1}){
            auto *o=out[t]=ggml_custom_4d(ctx,t?(ms==4?GGML_TYPE_F32:GGML_TYPE_F16):GGML_TYPE_I32,
                     width,t?n:n/group,1,1,src,4,nullptr,GGML_N_TASKS_MAX,const_cast<char *>("ggml_internal_top_k_rows"));
            const int32_t params[]={cap,group};
            std::memcpy(&o->op_params[GGML_INTERNAL_OP_PARAMS],params,sizeof(params));
            ggml_set_output(o);ggml_build_forward_expand(graph,o);
        }
        need(ggml_graph_n_nodes(graph)==2+3*off,"graph");
        alloc=ggml_backend_alloc_ctx_tensors(ctx,dev);
        need(alloc && ggml_backend_buffer_get_size(alloc)<(96ull<<20),"allocation");
        need(ggml_nbytes(out[0])+ggml_nbytes(out[1])==result.size(),"output layout");
        for(auto *o:out)need(ggml_backend_supports_op(dev,o),"dispatch");
    }
    ~test(){ggml_backend_buffer_free(alloc);ggml_free(ctx);}
    void reference(){
        std::fill(expected.begin(),expected.end(),0x5a);
        const int cells=n/group*width;
        auto live=[&](int r,int p){
            if(p<0 || p>=k)return false;
            uint32_t u=bits[r*ps+off+p];float f;
            std::memcpy(&f,&u,4);
            // No fast-math flags. Quiet NaNs and -inf fail this comparison.
            return f>-std::numeric_limits<float>::infinity();
        };
        for(int g=0;g<n/group;++g){
            int slot=0;
            auto emit=[&](int c,int active){
                need(slot<width,"oracle width");
                int32_t id=(c<0||c>=cap||!active)?-1:c;
                std::memcpy(expected.data()+4*(g*width+slot),&id,4);
                for(int t=0;t<group;++t){
                    const bool keep=id>=0 && (active&(1<<t));
                    uint32_t mask=keep?0:(ms==4?0xff800000u:0xfc00u);
                    std::memcpy(expected.data()+4*cells+ms*((g*group+t)*width+slot),&mask,ms);
                }
                ++slot;
            };
            if(group==1){
                auto begin=ids.begin()+g*pi+off;
                std::vector<int32_t> v(begin,begin+top);
                std::stable_sort(v.begin(),v.end());
                for(int p:v) {
                    bool ok=live(g,p);
                    for(int j=0;j<b;++j)emit(ok?blocks[b*p+j]:-1,ok);
                }
            }else{
                std::map<int,int> owners;
                for(int t=0;t<group;++t)for(int i=0;i<top;++i){
                    int r=g*group+t,p=ids[r*pi+off+i];
                    if(live(r,p))owners[p]|=1<<t;
                }
                for(auto kv:owners)for(int j=0;j<b;++j)emit(blocks[b*kv.first+j],kv.second);
            }
            for(int t=0;t<group;++t)for(int j=0;j<extras;++j)emit(tail[(g*group+t)*pe+off+j],1<<t);
            while(slot<width)emit(-1,0);
        }
    }
    void fill(int phase){
        std::fill(ids.begin(),ids.end(),-203);
        std::fill(tail.begin(),tail.end(),-204);
        std::fill(bits.begin(),bits.end(),0xff800000u);
        for(int i=0;i<k*b;++i)blocks[i]=int((uint32_t(i)*113u+257u*phase)%cap);
        for(int t=0;t<n;++t){
            for(int j=0;j<top;++j){
                int p=(t*991+j*101+phase*5)%k;
                if(phase==1){
                    const int edge[]={-1,INT32_MIN,k,k+1,INT32_MAX,0,1,k-1,1,k-1,2,3,4,5,6,7};
                    if(j<16)p=edge[j];
                    else if(j%11==0)p=7;
                }
                ids[t*pi+off+j]=p;
                if(p>=0&&p<k&&phase!=2){
                    const uint32_t score[]={0xff800000u,0x7fc00101u,0xffc00001u,0x80000000u,
                                             0x7f800000u,0u,0xff7fffffu,0x3f800000u};
                    bits[t*ps+off+p]=phase==1?score[(p+t)&7]:0x3f800000u;
                }
            }
            for(int j=0;j<extras;++j)tail[t*pe+off+j]=phase==1?(j==0?-1:j==1?cap:cap-1):t*extras+j+phase;
        }
        if(phase==1) {
            int32_t invalid[]={-9,cap,cap+1,cap-1};
            for(int j=0;j<4;++j)blocks[b*7+j]=invalid[j];
        }
        const void *ptrs[]={ids.data(),bits.data(),blocks.data(),tail.data()};
        for(int j=0;j<4;++j) ggml_backend_tensor_set(base[j],ptrs[j],0,ggml_nbytes(base[j]));
        reference();
    }
    void run(){need(ggml_backend_graph_compute(dev,graph)==GGML_STATUS_SUCCESS,"compute");}
    void read(){
        ggml_backend_tensor_get(out[0],result.data(),0,ggml_nbytes(out[0]));
        ggml_backend_tensor_get(out[1],result.data()+ggml_nbytes(out[0]),0,ggml_nbytes(out[1]));
        need(expected==result,"CPU bytes");
    }
    void check(int step,FILE *file){
        read();
        if(file)need(std::fwrite(result.data(),1,result.size(),file)==result.size(),"write");
        std::printf("BJ_OK %d %d %d %d %zu\n",k,n,m,step,result.size());
    }
    void proof(FILE *file){
        bytes first;
        for(int step=0;step<4;++step){
            std::fprintf(stderr,"BJ_STEP %d %d %d %d\n",k,n,m,step);
            fill(step%3);run();check(step,file);
            if(!step)first=result;
            else need((first==result)==(step==3),"changed input");
        }
    }
    void timing(){
        fill(0);for(int i=0;i<4;++i)run();
        check(0,nullptr);
        int runs=0;
        long long begin=now_us();
        auto start=timer::now();
        do{run();++runs;}while(timer::now()-start<std::chrono::milliseconds(7500));
        long long ns=std::chrono::duration_cast<std::chrono::nanoseconds>(timer::now()-start).count();
        long long end=now_us();
        read();
        std::printf("BJ_TIME %d %d %d 0 %lld %lld %d %lld\n",k,n,m,begin,end,runs,ns);
    }
};
int main(int argc,char **argv){
    need(argc==4,"args");
    auto dev=ggml_backend_vk_init(0);
    need(dev&&!std::strcmp(ggml_backend_name(dev),"Vulkan0"),"device");
    if(!std::strcmp(argv[1],"test")){
        need(!std::strcmp(argv[2],"all"),"group");
        auto file=std::fopen(argv[3],"wbx");need(file!=nullptr,"output");
        for(auto s:shapes)test(dev,s).proof(file);
        need(std::fclose(file)==0,"close");
    }else{
        int a=std::atoi(argv[2]),b=std::atoi(argv[3]);
        need(!std::strcmp(argv[1],"perf")&&((a==0&&b==4)||(a==5&&b==9)||(a==10&&b==13)||(a==14&&b==16)),"timing group");
        for(int i=a;i<=b;++i)test(dev,shapes[i]).timing();
    }
    ggml_backend_free(dev);
    std::puts("COMPLETE");
    return 0;
}
