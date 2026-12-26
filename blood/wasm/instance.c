// One module instance per call, just like the JS wrapper. The wrapper owns
// every allocation until it releases that instance.
typedef unsigned int Size;
extern void *blood_alloc(Size size, Size alignment);
extern void blood_free(void *ptr, Size size);
extern unsigned char __heap_base;
struct Module {
    const unsigned char *name, *text;
    Size name_len, text_len;
    struct Module *next;
};
static struct Module *modules;
static Size result_len;

__attribute__((import_module("env"), import_name("es_print")))
extern void host_print(const unsigned char *, Size);
__attribute__((import_module("env"), import_name("es_now")))
extern double host_now(void);
long long es_seconds(void) { return (long long)(host_now() / 1000); }
void es_line(const unsigned char *text, Size n) { host_print(text, n); }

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

// If the caller supplies extra pages before initialization, put a page of
// long-lived argument and result buffers at the top. Give the space below
// it back to the runtime for temporary values. Both allocations go through
// Blood so its free list and the host can never claim the same bytes.
static unsigned char *arena;
static Size remaining;
static _Bool initialized;

static void init_buffers(void) {
    initialized = 1;
    Size pages = __builtin_wasm_memory_size(0);
    Size first = ((Size)&__heap_base + 65535) >> 16;
    if (pages <= first + 1) return;
    Size gap = ((pages - 1) << 16) - (Size)&__heap_base;
    // Blood limits the size of a single request to INT_MAX.
    Size half = (gap / 2) & ~15u;
    void *lo = blood_alloc(half, 16);
    if (!lo) return;
    void *hi = blood_alloc(gap - half, 16);
    if (hi) {
        arena = blood_alloc(65536 - 64, 16);
        blood_free(hi, gap - half);
    }
    blood_free(lo, half);
    if (arena) remaining = 65536 - 64;
}

__attribute__((export_name("es_alloc")))
void *es_alloc(Size size) {
    if (!initialized) init_buffers();
    if (!size) size = 1;
    if (size > remaining) return blood_alloc(size, 16);
    unsigned char *out = arena;
    Size used = (size + 15) & ~15u;
    arena += used;
    remaining -= used;
    return out;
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

extern Size es_run(const unsigned char *, Size, const unsigned char *, Size, int, const unsigned char *, Size, int, int);
__attribute__((export_name("es_check")))
Size es_check(const unsigned char *root, Size n, const unsigned char *config, Size len, int deadlock);

__attribute__((export_name("es_check_graph")))
Size es_check_graph(const unsigned char *root, Size n, const unsigned char *config, Size len, int deadlock,
                    int stored, const unsigned char *variable, Size width) {
    struct Module *m = find(root, n);
    if (m) return es_run(m->text, m->text_len, config, len, deadlock, variable, width, variable != 0, stored);
    return es_run(root, 0, config, len, deadlock, variable, width, variable != 0, stored);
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

__attribute__((export_name("es_check_stored")))
Size es_check_stored(const unsigned char *root, Size n, const unsigned char *config, Size len, int deadlock) {
    return es_check_graph(root, n, config, len, deadlock, 1, 0, 0);
}

// The JS wrapper accepts tagged 9-byte bindings. Tag zero carries a number,
// tag one a (pointer, length) pair. A row is valid only during the SQL call.
__attribute__((import_module("env"), import_name("es_sql")))
extern void sql(const char *, Size, const void *, Size);
#define SQL(query, args, len) sql(query, sizeof(query) - 1, args, len)
struct __attribute__((packed)) Bindings {
    unsigned char numeric;
    double first;
    unsigned char blob;
    const void *bytes;
    Size len;
};

void es_open(void) {
    SQL("CREATE TABLE IF NOT EXISTS everystate_chunks (first INTEGER PRIMARY KEY, data BLOB NOT NULL)", 0, 0);
    SQL("DELETE FROM everystate_chunks", 0, 0);
}

void es_put(unsigned long long first, const void *bytes, Size len) {
    struct Bindings b = {0, first, 1, bytes, len};
    SQL("INSERT INTO everystate_chunks (first, data) VALUES (?, ?)", &b, sizeof b);
}

static double expected;
static Size capacity;
static unsigned char *target;
static _Bool received;

__attribute__((export_name("es_sql_row")))
void es_sql_row(double first, const unsigned char *data, Size len) {
    if (!target || first != expected || len != capacity) return;
    for (Size i = 0; i < len; ++i) target[i] = data[i];
    received = 1;
}

_Bool es_get(unsigned long long first, unsigned char *bytes, Size len) {
    struct Bindings b = {0, first, 0, 0, 0};
    expected = first;
    capacity = len;
    target = bytes;
    received = 0;
    SQL("SELECT first, data FROM everystate_chunks WHERE first <= ? ORDER BY first DESC LIMIT 1", &b, 9);
    target = 0;
    return received;
}
