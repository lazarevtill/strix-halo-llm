    // With two continuing long prefills each paid turn must alternate.
    for (int dec : {1,2}) for (int n : {1,2,4,8}) {
        Test t(true,8);
        t.multi_steps=n;
        t.add(1,30000);
        if (dec==2) t.add(2,0,SLOT_STATE_GENERATING);
        bool ok=true;
        for (int c=0;c<10;++c) {
            t.tick();
            ok=ok && t.batch.size()==512 && t.batch.tokens[dec].id_slot==c%2 && t.mixed_wait==n;
            for (int j=0;j<n;++j) {
                t.tick();
                ok=ok && t.batch.size()==dec && t.mixed_wait==n-j-1;
            }
        }
        CHECK(ok);
    }
    // Compare the single pending prompt against the same policy with multi-step pacing disabled.
    for (int dec : {1,2,3}) for (int n : {0,2,4,8}) {
        Test t(true,8), old(true,8);
        t.multi_steps=n;
        for (int i=1;i<dec;++i) {
            t.add(3-i,0,SLOT_STATE_GENERATING);
            old.add(3-i,0,SLOT_STATE_GENERATING);
        }
        bool ok=true;
        for (int j=0;j<130;++j) {
            t.tick();old.tick();
            ok=ok && t.batch.size()==old.batch.size() && t.mixed_wait==old.mixed_wait &&
                t.slots[0].prompt.count==old.slots[0].prompt.count && !t.paid_multi;
        }
        CHECK(ok);
    }
    // Changing any participant, including a non-leading decoder, cancels the old grant.
    for (int issue=0;issue<20;++issue) {
        Test t(true,8);
        t.multi_steps=4;
        t.add(1,30000);
        t.add(2,0,SLOT_STATE_GENERATING);
        t.tick();
        bool had=t.paid_multi && t.mixed_wait==4;
        auto & s=t.slots[1];
        switch (issue) {
            case  0: t.slots[1]={};break;
            case  1: t.slots[3]={};break;
            case  2: ++t.tasks[1].id;break;
            case  3: ++t.tasks[3].id;break;
            case  4: std::swap(t.tasks[2].id,t.tasks[3].id);break;
            case  5: s.state=SLOT_STATE_STARTED;break;
            case  6: t.tasks[1].total=4095;break;
            case  7: s.n_tokens_split=1024;break;
            case  8: s.id_slot_donor=0;break;
            case  9: s.shares_cells=true;break;
            case 10: t.tasks[1].n_tokens_shared=100;break;
            case 11: s.lora.push_back(1);break;
            case 12: t.tasks[1].tokens.count=1;break;
            case 13: s.state=SLOT_STATE_PREEMPTED;break;
            case 14: s.state=WAIT;break;
            case 15: t.add(2,120,SLOT_STATE_STARTED);break;
            case 16: s.unbatch=true;break;
            case 17: t.tasks[3].id=-1;break;
            case 18: s.state=SLOT_STATE_GENERATING;t.add(2,50000);break;
            case 19: t.tasks[3].parent=true;break;
        }
        t.tick();
        CHECK(had && t.batch.size()>4);
    }
    for (int n : {1,2,4,8}) {
        Test t(true,8);
        t.multi_steps=n;t.short_burst=7;t.short_hold=true;
        t.add(0,300000);t.add(1,300000);
        bool ok=true;
        for (int j=0;j<200;++j) {
            t.slots[2]={};
            if (j%3==1) t.add(2,4,SLOT_STATE_STARTED);
            if (j%3==2) t.add(2,0,SLOT_STATE_GENERATING);
            t.tasks[2].id=1000+j;
            t.tick();
            if (j%3==1) ok=ok && t.batch.size()>1;
        }
        CHECK(ok && t.slots[0].prompt.count>10000 && t.slots[1].prompt.count>10000);
    }
    {
        Test t(true,8);
        t.multi_steps=4;t.add(1,4096);
        t.tick();t.tick();
        CHECK(t.batch.size()==1 && t.mixed_wait==3);
    }
    {
        Test t(true,8);
        t.multi_steps=4;t.add(1,30000,SLOT_STATE_STARTED);
        t.slots[1].prompt.count=600000;
        t.tick();t.tick();
        CHECK(t.batch.size()==512 && t.slots[1].prompt.count==511 && !t.paid_multi);
    }
    {
        Test t(true,8);
        t.multi_steps=4;t.add(1,30000);t.add(2,30000);
        bool ok=true;
        for (int j=0;j<30;++j) {
            t.tick();
            ok=ok && (j%5 ? t.batch.size()==1 : t.batch.size()==512 && t.batch.tokens[1].id_slot==(j/5)%3);
        }
        CHECK(ok);
    }
    {
        Test t(true,8);
        t.multi_steps=4;t.add(1,30000);
        t.tick();t.add(2,12,SLOT_STATE_STARTED);t.tick();
        CHECK(t.batch.size()>1 && !t.paid_multi);
    }
