#ifndef LP_H
#define LP_H
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define LIMIT 98304
typedef enum {
  END = 256,
  ID,
  NUM,
  STR,
  ARROW,
  SET,
  EQ,
  NE,
  LE,
  GE,
  TASK,
  BIND,
  VARY,
  GIVE,
  WHEN,
  ELSE,
  CYCLE,
  UNSAFE,
  SHOW,
  TRUE_L,
  FALSE_L,
  I64,
  LP_BOOL,
  RECORD,
  LP_TEXT,
  LP_FREE,
  MUT,
  CHOICE,
  LP_MATCH,
  LP_USE,
  LP_PUB,
  LP_CONST,
  LP_EXTERN,
  LP_EXPORT,
  LP_VOID,
  C_INT,
  QUAL_ID,
  PTR,
  LP_REAL,
  LP_RUNE,
  LP_SHL,
  LP_SHR
} Kind;
typedef struct {
  int k, pos, len, unit;
} Token;
extern char strings[2097154];
extern char source[1048577];
extern Token tokens[LIMIT + 1];
enum { MODULE_LIMIT = 128 };
extern const char *files[MODULE_LIMIT];
extern int starts[MODULE_LIMIT], file_count;
void scan_unit(int unit, size_t end);
void modules(const char *file, size_t len);
bool same_global(Token a, Token b);
void scan(const char *file, size_t len);
void diagnostic(Token t, int code, const char *why, const char *hint);
bool same(Token a, Token b);
#define FAIL(t, c, w, h) diagnostic(t, c, w, h)
enum {
  NEG = 400,
  DEREF,
  CALL,
  STORE,
  FIELD,
  MAKE,
  PART,
  ADDRESS,
  FIELD_PTR,
  WRITE,
  DISCARD,
  LP_BREAK,
  LP_CONTINUE,
  LP_BIT_AND
};
typedef struct Node Node;
enum { LIVE, CONSUMED, MAYBE_CONSUMED };
struct Node {
  unsigned char life;
  bool writes_text, narrow, statement;
  int abi;
  int op, type, id, spec, origin, policy;
  Token t;
  Node *a, *b, *c, *next;
  int64_t value;
};
enum {
  FIRST_TYPE = 1000,
  REC = 600,
  ARRAY,
  INDEX,
  INDEX_PTR,
  READ_AT,
  MATERIALIZE,
  LENGTH,
  SLICE,
  VIEW,
  VIEW_PTR,
  MEASURE,
  CONCAT,
  TEXT_EQ,
  TEXT_NE,
  LP_INPUT,
  CHARS,
  BYTES,
  CODE,
  SUB,
  NEW_BUF,
  NEW_ARENA,
  CARVE,
  TRANSFER,
  RELEASE,
  TEXT_MARK,
  TEXT_RESET,
  NEW_POOL,
  CLAIM,
  CLEAR_OWNER,
  PACK_CASE,
  CASE_TAG,
  WORKER,
  UNPACK_CASE,
  BUF_TYPE = 700,
  POOL_TYPE,
  LEASE_TYPE,
  ARENA_TYPE,
  REGION_TYPE
};
typedef struct {
  int kind, size, count, elem, spec, storage;
  bool has_text, mutable_view, result;
  Token name;
  Node *fields;
  char code[24];
} Layout;
extern Layout layouts[LIMIT];
extern int last_type;
int resource_type(int storage, int elem, Token t);
int view_type(int elem, Token t, bool mut);
int slice_type(int elem, Token t);
int sequence(int elem, int count, Token t);
int find_record(Token name);
int new_type(int kind, Token name);
void add_variant(int type, Node *p);
void add_member(int type, Node *p);
void plain(int type, Token t);
Node *node(int op, Token t);
void reset_tree(void);
bool builtin(Token t);
void reset_constants(void);
void add_constant(Node *n, bool global);
void resolve_constants(void);
Node *constant(Token t);
int const_scope(void);
void end_constants(int saved);
void evaluate(Node *n, int depth);
int64_t integer_value(Token t);
Node *parse(void);
Node *analyze(Node *list);
Node *analyze_unit(Node *list, bool library);
void expect(Node *n, int type);
void binary(Node *n);
bool resource(int type);
bool disjoint(const Node *left, const Node *right);
void exclusive(Node *v, Node **locals, int count, const Node *access);
void consume(Node *v, Node **locals, int count);
void binding(Node *n);
void access_ptr(Node *n, int unsafe_depth);
void writable(Node *n, Node *var);
enum { LABEL = 500, JUMP, BR, ALLOC, PARAM };
typedef struct {
  int op, x, y, z, type, next, abi, initial;
  Token symbol;
  bool narrow;
  int64_t num;
} Inst;
extern Inst ir[LIMIT * 6];
extern int length;
extern bool dynamic_text, escaping_text;
void lower(Node *list);
void fold(void);
void llvm(FILE *out, int entry, bool freestanding);
#endif
