// A connection owns at most one prepared statement. Operations on different
// connections can run concurrently. No database or statement pointer escapes.
#include "locks.h"
#include "../compiler/include/utf8.h"
#include <limits.h>
#include <string.h>
#ifndef _WIN32
#include <dlfcn.h>
#endif

const char *lp_concat(const char *, const char *);

typedef struct sqlite3 Db;
typedef struct sqlite3_stmt Statement;
typedef void (*Destructor)(void *);
enum { INTEGER = 1, TEXT_VALUE = 3, NULL_VALUE = 5, ROW = 100, DONE = 101 };

// Use the system SQLite library without requiring development headers.
static struct {
  int (*open)(const char *, Db **);
  int (*close)(Db *);
  int (*prepare_v2)(Db *, const char *, int, Statement **, const char **);
  int (*bind_int64)(Statement *, int, int64_t);
  int (*bind_text)(Statement *, int, const char *, int, Destructor);
  int (*bind_null)(Statement *, int);
  int (*step)(Statement *);
  int (*finalize)(Statement *);
  int (*column_count)(Statement *);
  int (*column_type)(Statement *, int);
  int64_t (*column_int64)(Statement *, int);
  const unsigned char *(*column_text)(Statement *, int);
  int (*column_bytes)(Statement *, int);
} dbapi;

static int load_library(void) {
#ifdef _WIN32
  HMODULE lib = LoadLibraryExW(L"winsqlite3.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
#define SYMBOL(name) GetProcAddress(lib, name)
  typedef FARPROC Symbol;
#else
  void *lib = dlopen("libsqlite3.so.0", RTLD_NOW | RTLD_LOCAL);
#define SYMBOL(name) dlsym(lib, name)
  typedef void *Symbol;
#endif
  if (!lib) return 0;
#define LOAD(name) do { \
    Symbol sym = SYMBOL("sqlite3_" #name); \
    if (!sym) goto failed; \
    memcpy(&dbapi.name, &sym, sizeof sym); \
  } while (0)
  LOAD(open);
  LOAD(close);
  LOAD(prepare_v2);
  LOAD(bind_int64);
  LOAD(bind_text);
  LOAD(bind_null);
  LOAD(step);
  LOAD(finalize);
  LOAD(column_count);
  LOAD(column_type);
  LOAD(column_int64);
  LOAD(column_text);
  LOAD(column_bytes);
#undef LOAD
#undef SYMBOL
  return 1;
failed:
#ifdef _WIN32
  FreeLibrary(lib);
#else
  dlclose(lib);
#endif
  return 0;
}

typedef struct {
  Db *db;
  Statement *statement;
  int64_t db_id, stmt_id;
  int busy, state;
} Connection;

static Connection pool[CAPACITY];
static int loaded;

static Connection *claim(int64_t id, int statement) {
  if (id <= 0) return NULL;
  Connection *slot = NULL;
  enter();
  for (int i = 0; i < CAPACITY; ++i) {
    Connection *c = &pool[i];
    if (!c->busy && (statement ? c->stmt_id : c->db_id) == id) {
      c->busy = 1;
      slot = c;
      break;
    }
  }
  leave();
  return slot;
}

static void release(Connection *c) {
  enter();
  c->busy = 0;
  leave();
}

int64_t larstd_sql_open(const char *path) {
  enter();
  if (!loaded) loaded = load_library() ? 1 : -1;
  int available = loaded > 0;
  leave();
  if (!available) return -1;
  Db *db = NULL;
  if (dbapi.open(path, &db)) {
    if (db) dbapi.close(db);
    return 0;
  }
  int64_t id = 0;
  enter();
  for (int i = 0; i < CAPACITY; ++i)
    if (!pool[i].busy && !pool[i].db_id) {
      id = next_id();
      if (id) pool[i] = (Connection){.db = db, .db_id = id};
      break;
    }
  leave();
  if (!id) dbapi.close(db);
  return id;
}

int64_t larstd_sql_close(int64_t id) {
  Connection *c = claim(id, 0);
  if (!c) return 0;
  int ok = !c->statement && !dbapi.close(c->db);
  if (ok) {
    c->db_id = 0;
    c->db = NULL;
  }
  release(c);
  return ok;
}

int64_t larstd_sql_prepare(int64_t id, const char *sql) {
  Connection *c = claim(id, 0);
  if (!c) return 0;
  int64_t key = 0;
  const char *tail;
  Statement *stmt = NULL;
  if (!c->statement && !dbapi.prepare_v2(c->db, sql, -1, &stmt, &tail) && stmt) {
    if (!tail[strspn(tail, " \t\r\n")]) {
      enter();
      key = next_id();
      leave();
    }
    if (!key) dbapi.finalize(stmt);
    else {
      c->statement = stmt;
      c->stmt_id = key;
      c->state = 0;
    }
  }
  release(c);
  return key;
}

int64_t larstd_sql_finish(int64_t id) {
  Connection *c = claim(id, 1);
  if (!c) return 0;
  int ok = dbapi.finalize(c->statement) == 0;
  c->statement = NULL;
  c->stmt_id = 0;
  release(c);
  return ok;
}

int64_t larstd_sql_bind(int64_t id, int64_t pos, int64_t type, int64_t value,
                        const char *text) {
  if (pos <= 0 || pos > INT_MAX) return 0;
  Connection *c = claim(id, 1);
  if (!c) return 0;
  int ok = 0;
  if (!c->state) {
    Statement *stmt = c->statement;
    if (type == INTEGER)
      ok = !dbapi.bind_int64(stmt, (int)pos, value);
    else if (type == NULL_VALUE)
      ok = !dbapi.bind_null(stmt, (int)pos);
    else if (type == TEXT_VALUE)
      // SQLITE_TRANSIENT makes SQLite take its own copy of this LarProg text.
      ok = !dbapi.bind_text(stmt, (int)pos, text, -1, (Destructor)-1);
  }
  release(c);
  return ok;
}

int64_t larstd_sql_step(int64_t id) {
  Connection *c = claim(id, 1);
  if (!c) return -1;
  int64_t result = -1;
  if (!c->state || c->state == ROW) {
    c->state = dbapi.step(c->statement);
    if (c->state == ROW) result = 1;
    if (c->state == DONE) result = 0;
  }
  release(c);
  return result;
}

static int column_type(Connection *c, int64_t index) {
  if (c->state != ROW || index < 0 || index >= dbapi.column_count(c->statement))
    return 0;
  return dbapi.column_type(c->statement, (int)index);
}

int64_t larstd_sql_number(int64_t id, int64_t index, int64_t *value) {
  Connection *c = claim(id, 1);
  if (!c) return 0;
  int type = column_type(c, index);
  if (type == INTEGER)
    *value = dbapi.column_int64(c->statement, (int)index);
  release(c);
  return type;
}

const char *lp_sqlite_text(int64_t id, int64_t *column) {
  int64_t index = *column;
  *column = -1;
  Connection *c = claim(id, 1);
  if (!c) return "";
  const char *result = "";
  if (column_type(c, index) == TEXT_VALUE) {
    const char *data = (const char *)dbapi.column_text(c->statement, (int)index);
    if (data) {
      int n = dbapi.column_bytes(c->statement, (int)index);
      const char *p = data;
      while (*p && decode_utf8(&p) >= 0) {}
      if (p == data + n) {
        result = lp_concat(data, "");
        *column = 0;
      }
    }
  }
  release(c);
  return result;
}
