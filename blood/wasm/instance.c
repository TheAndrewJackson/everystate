// One module instance per call, just like the JS wrapper. The wrapper owns
// every allocation until it releases that instance.
typedef unsigned int Size;
extern void *blood_alloc(Size size, Size alignment);
struct Module {
    const unsigned char *name, *text;
    Size name_len, text_len;
    struct Module *next;
};
static struct Module *modules;
static Size result_len;

static struct Module *find(const unsigned char *name, Size n) {
    for (struct Module *m = modules; m; m = m->next) {
        if (m->name_len != n) continue;
        Size i = 0;
        while (i < n && m->name[i] == name[i]) ++i;
        if (i == n) return m;
    }
    return 0;
}

Size es_source(const unsigned char *name, Size n, unsigned char *dst, Size capacity) {
    struct Module *m = find(name, n);
    if (!m) return 0;
    if (capacity >= m->text_len)
        for (Size i = 0; i < m->text_len; ++i) dst[i] = m->text[i];
    return m->text_len;
}

__attribute__((export_name("es_alloc")))
void *es_alloc(Size size) {
    return blood_alloc(size ? size : 1, 16);
}

__attribute__((export_name("es_add_module")))
void es_add_module(const unsigned char *name, Size n, const unsigned char *text, Size len) {
    struct Module *module = es_alloc(sizeof *module);
    if (!module) __builtin_trap();
    *module = (struct Module){name, text, n, len, modules};
    modules = module;
}

__attribute__((export_name("es_result_len")))
Size es_result_len(void) { return result_len; }

void *es_output(const unsigned char *data, Size len) {
    unsigned char *out = es_alloc(len);
    if (!out) __builtin_trap();
    for (Size i = 0; i < len; ++i) out[i] = data[i];
    result_len = len;
    return out;
}

extern Size es_run(const unsigned char *, Size, const unsigned char *, Size, int, const unsigned char *, Size, int);
__attribute__((export_name("es_check")))
Size es_check(const unsigned char *root, Size n, const unsigned char *config, Size len, int deadlock);

__attribute__((export_name("es_check_graph")))
Size es_check_graph(const unsigned char *root, Size n, const unsigned char *config, Size len, int deadlock,
                    int stored, const unsigned char *variable, Size width) {
    (void)stored; // The wrapper rejects storage when es_check_stored is absent.
    struct Module *m = find(root, n);
    if (m) return es_run(m->text, m->text_len, config, len, deadlock, variable, width, variable != 0);
    return es_run(root, 0, config, len, deadlock, variable, width, variable != 0);
}

Size es_check(const unsigned char *root, Size n, const unsigned char *config, Size len, int deadlock) {
    return es_check_graph(root, n, config, len, deadlock, 0, 0, 0);
}

extern Size es_replay(const unsigned char *, Size, const unsigned char *, Size, const unsigned char *, Size, Size, Size, Size);

__attribute__((export_name("es_conform")))
Size es_conform(const unsigned char *root, Size n, const unsigned char *config, Size len,
                const unsigned char *trace, Size size, Size hidden, Size limit, Size flags) {
    struct Module *m = find(root, n);
    return es_replay(m ? m->text : root, m ? m->text_len : 0, config, len, trace, size, hidden, limit, flags);
}

__attribute__((import_module("env"), import_name("es_now")))
extern double es_now(void);
extern Size es_sample(const unsigned char *, Size, const unsigned char *, Size, int, double, int, double, double);

__attribute__((export_name("es_simulate")))
Size es_simulate(const unsigned char *root, Size n, const unsigned char *cfg, Size len, int deadlock,
                 double traces, int depth, double seed, double aril) {
    struct Module *m = find(root, n);
    return es_sample(m ? m->text : root, m ? m->text_len : 0, cfg, len, deadlock,
                     traces, depth, seed == seed ? seed : es_now(), aril == aril ? aril : 0);
}
