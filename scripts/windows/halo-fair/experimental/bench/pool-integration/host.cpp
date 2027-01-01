// Weight-free CPU metadata test. All batches pass through the ordinary hybrid cache.
#include "llama-memory-hybrid-idx.h"
#include "llama-model.h"
#include "llama-batch.h"
#include "ggml-alloc.h"
#include "ggml-cpu.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <vector>
using namespace std::chrono;
using u32 = uint32_t;
static_assert(LLAMA_MAX_SEQ == 256 && sizeof(float)==4 && sizeof(ggml_fp16_t)==2);
constexpr int lanes=4, cap=1048576, cells=lanes*cap;
#define MUST(x) do { if (!(x)) { std::fprintf(stderr,"check failed at line %d\n",__LINE__); std::exit(2); } } while (0)
struct empty_spec final : llama_model {
    empty_spec() : llama_model(llama_model_params{}) {
        hparams.n_layer_all = 1;
        hparams.n_embd = 8;
        hparams.n_head_arr.fill(1);
        hparams.n_head_kv_arr.fill(1);
        hparams.n_embd_head_k_full = hparams.n_embd_head_v_full = 8;
        hparams.indexer_head_size = 8;
        hparams.indexer_kpool = 4;
        hparams.indexer_kpool_by_order = false;
        attn_rot = false;
    }
    void load_stats(llama_model_loader &) override { std::abort(); }
    void load_hparams(llama_model_loader &) override { std::abort(); }
    void load_vocab(llama_model_loader &) override { std::abort(); }
    bool load_tensors(llama_model_loader &) override { std::abort(); }
    void load_arch_hparams(llama_model_loader &) override { std::abort(); }
    void load_arch_tensors(llama_model_loader &) override { std::abort(); }
    std::unique_ptr<llm_graph_context> build_arch_graph(const llm_graph_params &) const override { std::abort(); }
};
bool omit_weights(int32_t) { return false; }
static unsigned hits=0, seen_marks=0;
static bool seen_compact=false, trace=false;
// Only the separate witness object calls this function. The ordinary pair has no call site.
void bm_observe(unsigned limit, bool active, unsigned marks) {
    MUST(trace && limit==80 && active==(marks<=80));
    ++hits;
    seen_compact=active;
    seen_marks=marks;
}
static int64_t utc() { return duration_cast<microseconds>(system_clock::now().time_since_epoch()).count(); }
static int64_t ns() { return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count(); }
static u32 bits(const float * p) { u32 n; std::memcpy(&n,p,4); return n; }
struct outputs {
    ggml_context_ptr arena;
    ggml_backend_buffer_ptr backing;
    ggml_tensor *pc, *pi, *pm, *ti, *sm, *ni, *nr, *np;
    int nw, nc, top;
    outputs(int nc_,int nw_,int q) : nc(nc_),nw(nw_),top(std::min(512,nc_)) {
        arena.reset(ggml_init({16*ggml_tensor_overhead(),nullptr,true}));
        MUST(arena);
        auto tab=[&](ggml_type t,int x,int y){return ggml_new_tensor_2d(arena.get(),t,x,y);};
        pc=tab(GGML_TYPE_I32,nc,1);
        pi=tab(GGML_TYPE_I32,4,nc);
        pm=tab(GGML_TYPE_F16,nc,q);
        ti=tab(GGML_TYPE_I32,3,q);
        sm=ggml_new_tensor_4d(arena.get(),GGML_TYPE_F32,4*top+3,1,1,q);
        ni=tab(GGML_TYPE_I32,4,nw);
        nr=tab(GGML_TYPE_I64,nw,1);
        np=tab(GGML_TYPE_I32,4*nw,1);
        backing.reset(ggml_backend_alloc_ctx_tensors_from_buft(arena.get(),ggml_backend_cpu_buffer_type()));
        MUST(backing);
        for (auto * t : {pc,pi,pm,ti,sm,ni,nr,np}) {
            MUST(ggml_backend_buffer_is_host(t->buffer) && ggml_is_contiguous(t));
            std::memset(t->data,0x5a,ggml_nbytes(t));
        }
    }
};
struct trial {
    empty_spec m;
    llama_memory_hybrid_idx mem;
    llama_batch_allocr alloc{1};
    int used=0, applied=0, tested=0;
    std::array<std::vector<int32_t>,lanes> physical;
    std::vector<unsigned char> representative;
    trial() : mem(m,true,GGML_TYPE_F16,GGML_TYPE_F16,false,cells,0,LLAMA_SWA_TYPE_NONE,
                  GGML_TYPE_F32,GGML_TYPE_F32,lanes,lanes,0,false,false,true,
                  omit_weights,omit_weights,omit_weights), representative(cells,0) {
        MUST(mem.get_mem_idx() && mem.get_mem_idx()->get_size()==cells);
        for(auto & lane:physical) lane.reserve(cap);
    }
    int length(int s) const { return int(physical[s].size()); }
    // Independent oracle. No deletions, sharing or holes, so physical IDs must append consecutively.
    // Every slot of all eight output tensors is checked, including padding and exact mask bits.
    void oracle(const outputs & t,int start,int count,int width) {
        const int length=start+count, all=width*(length/4), sentinel=(used+255)/256*256;
        const auto * cell=static_cast<int32_t *>(t.pc->data);
        const auto * idx=static_cast<int32_t *>(t.pi->data);
        const auto * mask=static_cast<ggml_fp16_t *>(t.pm->data);
        const auto * tail=static_cast<int32_t *>(t.ti->data);
        const auto * sel=static_cast<float *>(t.sm->data);
        const auto * fresh=static_cast<int32_t *>(t.ni->data);
        const auto * rep=static_cast<int64_t *>(t.nr->data);
        const auto * pos=static_cast<int32_t *>(t.np->data);
        int n=0;
        for(int s=0;s<width;++s) {
            const int first=(length/4)*s;
            for(int p=0;p<length/4;++p) {
                const int at=first+p;
                MUST(cell[at]==physical[s][p*4+3]);
                for(int j=0;j<4;++j) MUST(idx[4*at+j]==physical[s][p*4+j]);
                if(p>=start/4) {
                    MUST(n<t.nw && rep[n]==physical[s][p*4+3]);
                    for(int j=0;j<4;++j) {
                        MUST(fresh[4*n+j]==physical[s][p*4+j]);
                        MUST(pos[j*t.nw+n]==((j==0||j==3)?4*p:0));
                    }
                    ++n;
                }
            }
            for(int j=0;j<count;++j) {
                const int q=s*count+j, cur=start+j, visible=(cur+1)/4, rest=(cur+1)%4;
                for(int k=0;k<t.nc;++k)
                    MUST(mask[(size_t)q*t.nc+k]==((k>=first && k<first+visible)?0:0xfc00));
                for(int k=0;k<3;++k) MUST(tail[3*q+k]==(k<rest?physical[s][cur-k]:sentinel));
                for(int k=0;k<t.top*4+3;++k) {
                    bool ok = k<t.top*4 ? k<visible*4 : k<t.top*4+rest;
                    MUST(bits(sel+q*(4*t.top+3)+k)==(ok?0u:0xff800000u));
                }
            }
        }
        for(int i=all;i<t.nc;++i) {
            MUST(cell[i]==physical[0][start]);
            for(int j=0;j<4;++j) MUST(idx[4*i+j]==sentinel);
        }
        int pad=0;
        for(;n<t.nw;++n,++pad) {
            while(pad<cells && representative[pad]) ++pad;
            MUST(pad<cells && rep[n]==pad);
            for(int j=0;j<4;++j) MUST(fresh[4*n+j]==pad && pos[j*t.nw+n]==0);
        }
    }
    void append(int first,int width,int count,int tag=0) {
        const int start=length(first), q=count*width, fresh=width*((start+count)/4-start/4);
        MUST(first>=0 && width>0 && first+width<=lanes && count>0 && q<=324 && start+count<=cap);
        MUST(!tag || !first);
        llama_batch_ext batch(q,8,8,lanes,&mem,16,1);
        for(int s=first;s<first+width;++s) {
            MUST(length(s)==start);
            for(int j=0;j<count;++j) {
                int i=batch.add_token(s);
                llama_pos p=start+j;
                MUST(i==(s-first)*count+j && batch.set_token_id(i,(p+s)%16) && batch.set_token_pos(i,&p));
                MUST(batch.set_output(i,j+1==count));
            }
        }
        const int64_t wall=utc(), b=ns();
        MUST(alloc.init(batch,m.vocab,false));
        auto ctx=mem.init_batch(alloc,std::max(q,256),false);
        MUST(ctx && ctx->get_status()==LLAMA_MEMORY_STATUS_SUCCESS && ctx->apply());
        const int64_t prepared=ns()-b;
        ++applied;
        MUST(trace ? hits==unsigned(applied) && seen_marks==unsigned(fresh) && seen_compact==(fresh<=80) : hits==0);
        const auto & u=ctx->get_ubatch();
        MUST(u.n_seqs_unq==unsigned(width) && u.n_tokens==unsigned(q) && u.n_seq_tokens==unsigned(count));
        auto & c=*static_cast<llama_memory_hybrid_idx_context *>(ctx.get());
        MUST(c.get_idx() && c.get_n_stream()==1);
        const int cols=int(c.get_n_kpool()), nw=int(c.get_n_kpool_new());
        MUST(cols==64*(width*((start+count)/4)/64+1));
        MUST(nw==q/4+width && nw>=fresh);
        int64_t fill=0;
        std::unique_ptr<outputs> t;
        if(tag) {
            t=std::make_unique<outputs>(cols,nw,q);
            const int64_t a=ns();
            c.set_input_kpool(t->pc,t->pi,t->pm,t->ti,t->sm,t->ni,t->nr,&u,t->np);
            fill=ns()-a;
        }
        for(int i=0;i<q;++i) {
            int s=first+i/count;
            MUST(u.n_seq_id[i]==1 && u.seq_id[i][0]==s && u.pos[i]==length(s));
            physical[s].push_back(used);
            representative[used++]=length(s)%4==0;
        }
        MUST(c.get_idx()->get_n_kv()==unsigned((used+255)/256*256));
        const int64_t n=ns();
        MUST(!ctx->next());
        const int64_t advance=ns()-n;
        if(tag) {
            oracle(*t,start,count,width);
            ++tested;
            std::printf("CASE,%d,%d,%d,%d,%d,%d,%d,%d,%lld,%lld,%lld,%lld,%lld\n",
                tag,start,count,width,cols,nw,fresh,trace?int(seen_compact):-1,
                (long long) wall,(long long) utc(),(long long) prepared,(long long) fill,(long long) advance);
            std::fflush(stdout);
        }
    }
    void run(bool small) {
        append(0,4,80,80);    // 80 fresh marks, intentionally beyond ordinary batch size
        append(0,1,324,81);   // 81 marks force a dense fallback
        for(int s=1;s<4;++s) append(s,1,324);
        append(0,4,64,64);    // recover ordinary compact prefill
        for(int limit:{8192,135094,1000300,cap}) {
            int gap=limit-24-length(0);
            while(gap>0) {
                int step=std::min(64,gap);
                append(0,4,step);
                gap-=step;
            }
            for(int w:{1,2,4}) {
                for(int j=0;j<8;++j) append(0,w,1,limit);
                if(w<4) append(w,4-w,8);
            }
            for(int s=0;s<4;++s) MUST(length(s)==limit && mem.seq_pos_max(s)==limit-1);
            if(small) break;
        }
        MUST(used==(small?8192*4:cells) && tested==(small?27:99));
        std::printf("PASS,%d,%d,%d,%u\n",used,tested,applied,hits);
    }
};
int main(int argc,char **argv) {
    MUST(argc==3 && std::getenv("GGML_KPOOL_COMPACT") && std::strcmp(std::getenv("GGML_KPOOL_COMPACT"),"80")==0);
    trace=!std::strcmp(argv[1],"trace");
    MUST(trace || !std::strcmp(argv[1],"raw"));
    bool small=!std::strcmp(argv[2],"smoke");
    MUST(small || !std::strcmp(argv[2],"full"));
    llama_log_set([](ggml_log_level level,const char *,void *) {
        if(level==GGML_LOG_LEVEL_ERROR || level==GGML_LOG_LEVEL_WARN) std::exit(3);
    },nullptr);
    auto body=std::make_unique<trial>();
    body->run(small);
    return 0;
}
