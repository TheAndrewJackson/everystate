// The CLI opens at most one store. Resolve SQLite only for -store runs.
// All SQL values come through bindings. SQLite borrows a chunk until reset.
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#define load() LoadLibraryExA("winsqlite3.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32)
#define lookup(name) GetProcAddress(library, name)
#else
#include <dlfcn.h>
#ifdef __APPLE__
#define load() dlopen("/usr/lib/libsqlite3.dylib", RTLD_NOW)
#else
#define load() dlopen("libsqlite3.so.0", RTLD_NOW)
#endif
#define lookup(name) dlsym(library, name)
#endif

typedef struct sqlite3 DB;
typedef struct sqlite3_stmt Query;
static void *library;
static DB *db;
static Query *write_chunk, *read_chunk;
static int (*db_open)(const char *, DB **);
static int (*db_close)(DB *);
static int (*exec)(DB *, const char *, int (*)(void *,int,char **,char **), void *, char **);
static int (*prepare_v2)(DB *, const char *, int, Query **, const char **);
static int (*bind_int64)(Query *, int, long long);
static int (*bind_blob)(Query *, int, const void *, int, void (*)(void *));
static int (*step)(Query *);
static int (*column_bytes)(Query *, int);
static const void *(*column_blob)(Query *, int);
static int (*reset)(Query *), (*clear_bindings)(Query *), (*finalize)(Query *);
static const char *(*errmsg)(DB *);

bool es_db_open(const char *path, size_t size) {
    if (!library) library = load();
    if (!library || memchr(path, 0, size)) return false;
#define RESOLVE(fn, name) if (!(fn = (void *)lookup("sqlite3_" #name))) return false
    RESOLVE(db_open, open);
    RESOLVE(db_close, close);
    RESOLVE(exec, exec);
    RESOLVE(prepare_v2, prepare_v2);
    RESOLVE(bind_int64, bind_int64);
    RESOLVE(bind_blob, bind_blob);
    RESOLVE(step, step);
    RESOLVE(column_bytes, column_bytes);
    RESOLVE(column_blob, column_blob);
    RESOLVE(reset, reset);
    RESOLVE(clear_bindings, clear_bindings);
    RESOLVE(finalize, finalize);
    RESOLVE(errmsg, errmsg);
    char *name = malloc(size + 1);
    if (!name) return false;
    memcpy(name, path, size);
    name[size] = 0;
    int code = db_open(name, &db);
    free(name);
    return !code && !exec(db,
        "CREATE TABLE IF NOT EXISTS everystate_chunks (first INTEGER PRIMARY KEY, data BLOB NOT NULL);"
        "DELETE FROM everystate_chunks;", NULL, NULL, NULL)
        && !prepare_v2(db, "INSERT INTO everystate_chunks (first,data) VALUES (?,?)", -1, &write_chunk, NULL)
        && !prepare_v2(db, "SELECT data FROM everystate_chunks WHERE first = ?", -1, &read_chunk, NULL);
}

void es_db_close(void) {
    if (write_chunk) finalize(write_chunk);
    if (read_chunk) finalize(read_chunk);
    if (db) db_close(db);
    write_chunk = read_chunk = NULL;
    db = NULL;
}

uint64_t es_db_error(char *out, size_t n) {
    const char *s = db ? errmsg(db) : "SQLite is unavailable";
    if (strlen(s) < n) n = strlen(s);
    memcpy(out, s, n);
    return n;
}

bool es_db_put(uint64_t start, const void *data, size_t n) {
    Query *q = write_chunk;
    bool ok = !bind_int64(q, 1, start) && !bind_blob(q, 2, data, n, NULL) && step(q) == 101;
    int status = reset(q);
    clear_bindings(q);
    return ok && !status;
}

int es_db_get(uint64_t start, void *dst, size_t n) {
    Query *q = read_chunk;
    int result = -1;
    if (!bind_int64(q, 1, start)) {
        int rc = step(q);
        if (rc == 101) result = 0;
        if (rc == 100) {
            const void *data = column_blob(q, 0);
            result = data && column_bytes(q, 0) == (int)n;
            if (result) memcpy(dst, data, n);
        }
    }
    reset(q);
    return result;
}
