struct llama_memory_hybrid_idx {
    struct kpool_layout;
    std::unique_ptr<kpool_layout> kpool_lay;
    ~llama_memory_hybrid_idx();
    MockIdx *mem_idx=nullptr;
    struct {bool indexer_kpool_by_order;} hparams_idx{};
    bool kpool_shared=true;
    uint32_t ratio=4;
    static constexpr llama_pos POS_CLEAN=INT32_MAX;
    stale_t mem_idx_stale;
    uint32_t get_kpool()const{return ratio;}
    bool get_kpool_by_order()const{return hparams_idx.indexer_kpool_by_order;}
    MockIdx *get_mem_idx()const{return mem_idx;}
    const kpool_layout & kpool_layout_get()const;
    const kpool_layout & kpool_layout_update();
    uint32_t kpool_n_max()const;
};
struct llama_memory_hybrid_idx_context {
    llama_memory_hybrid_idx *mem;
    struct kpool_state;
    std::unique_ptr<kpool_state> kpool_st;
    size_t i_cur=0,i_kpool=0;
    stale_t mem_idx_stale_batch;
    std::vector<slot> sinfos_kpool;
    MockIdx *get_idx()const{return mem->mem_idx;}
    void kpool_build_state(const llama_ubatch&);
    const kpool_state& kpool_cur()const;
    uint32_t get_n_kpool()const;
    uint32_t get_n_kpool_new()const;
    void set_input_kpool(ggml_tensor*,ggml_tensor*,ggml_tensor*,ggml_tensor*,ggml_tensor*,ggml_tensor*,ggml_tensor*,const llama_ubatch*,ggml_tensor*)const;
};
