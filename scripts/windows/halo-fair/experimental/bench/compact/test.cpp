#include <algorithm>
#include <array>
#include <bitset>
#include <cassert>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iterator>
#include <memory>
#include <random>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
using namespace std;
using llama_pos=int32_t;
using llama_seq_id=int32_t;
constexpr int LLAMA_MAX_SEQ=256;
using stale_t=array<int32_t,LLAMA_MAX_SEQ>;
#define GGML_ASSERT(x) do{if(!(x))throw runtime_error(string(#x)+" in "+__FILE__+" line "+to_string(__LINE__));}while(0)
#define GGML_PAD(x,n) (((x)+(n)-1)/(n)*(n))
using ggml_fp16_t=uint16_t;
template<typename T> T llama_cast(float f){if constexpr(is_same_v<T,float>)return f;else return f==0?0:0xfc00;}
enum {GGML_TYPE_F16=2, GGML_TYPE_F32=4};
struct ggml_tensor{
    int64_t ne[4]; void *data,*buffer;int type;
    vector<uint8_t> bytes;
    ggml_tensor(int t,int64_t x, int64_t y=1,int64_t z=1):ne{x,y,1,z},type(t),bytes(x*y*z*t+16,0xa5){
        data=bytes.data(); buffer=data;
    }
};
bool ggml_backend_buffer_is_host(void*){return true;}
int64_t ggml_nelements(ggml_tensor*t){return t->ne[0]*t->ne[1]*t->ne[3];}
struct llama_ubatch{
    uint32_t n_tokens=0,n_seqs_unq=0;
    vector<int32_t>pos,n_seq_id,seq_id_unq;
    vector<vector<int32_t>>seq_id;
};
struct slot{vector<vector<uint32_t>>idxs{{}};size_t size()const{return idxs.at(0).size();}};
using Pos=set<pair<int32_t,uint32_t>>;
struct MockIdx {
    uint32_t capacity, streams;
    array<Pos,LLAMA_MAX_SEQ> positions;
    const auto &get_cells(int)const{return *this;}
    const auto &seq_pos_get(int s)const{return positions.at(s);}
    struct Ext{int x,y;};
    Ext ext_get(uint32_t c)const{return {int(c),int(c+1)};}
    uint32_t get_size()const{return capacity;}
    uint32_t get_n_kv()const{return capacity;}
    uint32_t get_n_stream()const{return streams;}
    uint32_t get_stream(int s)const{return streams==1?0:s;}
    uint32_t get_n_seq_max()const{return 4;}
};
namespace ref0{
#include "shim.inc"
#include "base.inc"
}
namespace opt{
#include "shim.inc"
#include "candidate.inc"
}
struct Batch:llama_ubatch{
    slot info;
    void add(pair<int32_t,uint32_t> p,vector<int> ids){
        ++n_tokens;pos.push_back(p.first);n_seq_id.push_back(int(ids.size()));seq_id.push_back(ids);
        info.idxs[0].push_back(p.second);
        for(int s:ids)if(find(seq_id_unq.begin(),seq_id_unq.end(),s)==seq_id_unq.end()){
            seq_id_unq.push_back(s);++n_seqs_unq;
        }
    }
};
struct Out{
    ggml_tensor cells,idx,mask,tail,sel,nidx,nrep,npos;
    int flags;
    Out(uint32_t t,uint32_t r,uint32_t p,uint32_t n,int f):
        cells(4,p),idx(4,r,p),mask((f&1)?2:4,p,t),tail(4,r-1,t),sel(4,4*r-((f&2)?1:0),1,t),
        nidx(4,r,n),nrep(8,n),npos(4,n*4),flags(f){}
    vector<const ggml_tensor*> all()const{return {&cells,&idx,&mask,&tail,&sel,&nidx,&nrep,&npos};}
    void compare(const Out&b)const{
        auto left=all(),right=b.all();
        for(size_t i=0;i<left.size();++i){
            GGML_ASSERT(left[i]->bytes==right[i]->bytes);
            for(auto it=left[i]->bytes.end()-16;it!=left[i]->bytes.end();++it)GGML_ASSERT(*it==0xa5);
        }
    }
};
template<class M,class C> struct Driver{
    M mem; C ctx{};
    Driver(MockIdx&i,uint32_t r,bool order){
        mem.mem_idx=&i;mem.ratio=r;mem.hparams_idx.indexer_kpool_by_order=order;
        mem.mem_idx_stale.fill(INT32_MAX);
        ctx.mem=&mem;
    }
    void setup(const Batch&u,bool reuse=false){
        ctx.i_cur=ctx.i_kpool=reuse?1:0;
        ctx.sinfos_kpool.assign(2,u.info);
    }
    void begin(const Batch&u){
        mem.kpool_layout_update();
        if(!ctx.i_cur){
            ctx.mem_idx_stale_batch=mem.mem_idx_stale;
            ctx.kpool_st=make_unique<typename C::kpool_state>();
        }
        ctx.kpool_build_state(u);
    }
    Out out(const Batch&u,int flags){
        return Out(u.n_tokens,mem.ratio,ctx.get_n_kpool(),ctx.get_n_kpool_new(),flags);
    }
    void fill(const Batch&u,Out&o){
        ctx.set_input_kpool(&o.cells,&o.idx,&o.mask,&o.tail,(o.flags&4)?nullptr:&o.sel,
                  &o.nidx,&o.nrep,&u,(o.flags&8)?nullptr:&o.npos);
    }
    __declspec(noinline) void step(const Batch&u,Out&o){
        begin(u);fill(u,o);ctx.kpool_st.reset();
    }
    double measure(const Batch&u,Out&o,int repeat){
        auto t=chrono::steady_clock::now();
        for(int j=0;j<repeat;++j)step(u,o);
        return chrono::duration<double,micro>(chrono::steady_clock::now()-t).count()/repeat;
    }
};
using A=Driver<ref0::llama_memory_hybrid_idx,ref0::llama_memory_hybrid_idx_context>;
using B=Driver<opt::llama_memory_hybrid_idx,opt::llama_memory_hybrid_idx_context>;
void bench(uint32_t cap,uint32_t streams,int workers,int active_len,int idle_len,int ratio,bool reuse=false){
    MockIdx idx{cap,streams};
    Batch u;
    for(int s=0;s<4;++s){
        auto &p=idx.positions[s];
        int len=s<workers?active_len:idle_len;
        for(int j=0;j<len;++j)p.emplace_hint(p.end(),j,(streams==1?s*(cap/4):0)+j);
        if(s<workers)u.add(*p.rbegin(),{s});
    }
    A a(idx,ratio,false); B b(idx,ratio,false);
    a.setup(u);b.setup(u);a.begin(u);b.begin(u);
    auto x=a.out(u,10),y=b.out(u,10);
    a.fill(u,x);b.fill(u,y);x.compare(y);
    for(int i=0;i<8;++i){
        int repeats=8;
        double ax,bx;
        if(i%2){bx=b.measure(u,y,repeats);ax=a.measure(u,x,repeats);}
        else{ax=a.measure(u,x,repeats);bx=b.measure(u,y,repeats);}
        x.compare(y);
        printf("B,%u,%u,%d,%d,%d,%d,%d,%.3f,%.3f\n",cap,streams,workers,active_len,idle_len,ratio,i,ax,bx);
    }
}
#include "checks.inc"
int main(int argc,char**argv)try{
    if(argc==2&&string(argv[1])!="bench")check();
    if(argc==2&&string(argv[1])=="bench"){
        for(int n:{1,2,4})for(int len:{8192,8193,131073})bench(4194304,1,n,len,131073,4);
        for(int n:{1,4})bench(1048576,4,n,8193,32769,4);
        bench(1048576,1,1,8193,0,4);
    }
    return 0;
}catch(const exception&e){fprintf(stderr,"%s\n",e.what());return 1;}
