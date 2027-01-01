#include "lp.h"
bool dynamic_text, escaping_text;
// Earlier arguments remain borrowed until their enclosing call completes.
static Node *loans[LIMIT];
static int loan_count;
static void check_loan(int slot, bool mut, Token use, const Node *access) {
  for (int i = 0; i < loan_count; i++)
    if (loans[i]->id == slot && (layouts[loans[i]->type].mutable_view || mut) &&
        !disjoint(loans[i], access))
      FAIL(use, 419, "overlapping call arguments",
           "use distinct sources or disjoint constant ranges");
}
static Node *locals[LIMIT], *functions, *current;
static int count, slots, unsafe_depth;
static bool named(Token t, const char *s) {
  return (size_t)t.len == strlen(s) && !memcmp(source + t.pos, s, t.len);
}
static Node *lookup_access(Token t, const Node *access) {
  if (constant(t))
    FAIL(t, 378, "constant has no writable storage",
         "use vary for mutable storage");
  if (t.k == QUAL_ID)
    FAIL(t, 513, "expected a value", "call the qualified task or constructor");
  for (int i = count; i > 0; i--)
    if (same(t, locals[i - 1]->t)) {
      int slot = locals[i - 1]->id;
      check_loan(slot, false, t, access);
      for (int j = i; j < count; j++) {
        Node *init = locals[j]->a;
        if (init && init->op == VIEW && layouts[init->type].mutable_view &&
            init->id == slot && !disjoint(init, access))
          FAIL(t, 420, "source exclusively borrowed",
               "use the mutable slice until the block ends");
      }
      if (locals[i - 1]->life == MAYBE_CONSUMED)
        FAIL(t, 411, "owner not live on every path",
             "move or free only after the last common use");
      if (locals[i - 1]->life == CONSUMED)
        FAIL(t, 413, "owner already moved or freed",
             "use the new owner or remove this operation");
      return locals[i - 1];
    }
  FAIL(t, 302, "unknown local", "declare in this scope before use");
  return NULL;
}
static Node *lookup(Token t) { return lookup_access(t, NULL); }
static void resolve_name(Node *n, const Node *access) {
  Node *v = constant(n->t);
  if (!v)
    v = lookup_access(n->t, access);
  if (v->op == LP_CONST) {
    n->op = v->type == LP_TEXT ? STR : NUM;
    n->value = v->value;
  } else
    n->id = v->id;
  n->type = v->type;
}
static void declare(Node *n) {
  if (constant(n->t))
    FAIL(n->t, 371, "constant already declared",
         "choose a distinct local name");
  for (int i = 0; i < count; i++)
    if (same(n->t, locals[i]->t))
      FAIL(n->t, 303, "duplicate binding", "choose another name");
  binding(n);
  n->id = slots++;
  locals[count++] = n;
}
static Node *variant(int type, Token t) {
  Node *v = layouts[type].fields;
  while (v && !(layouts[type].result ? named(t, v->id ? "Err" : "Ok")
                                     : same(v->t, t)))
    v = v->next;
  if (!v)
    FAIL(t, 354, "unknown variant", "check the choice declaration");
  return v;
}
static void expression(Node *n, int depth) {
  if (depth > 192)
    FAIL(n->t, 304, "expression too deep", "introduce intermediate bindings");
  switch (n->op) {
  case STR:
    n->type = LP_TEXT;
    break;
  case NUM: {
    int64_t v = integer_value(n->t);
    n->type = I64;
    n->value = v;
    break;
  }
  case TRUE_L:
  case FALSE_L:
    n->type = LP_BOOL;
    n->value = n->op == TRUE_L;
    break;
  case ID:
    resolve_name(n, NULL);
    break;
  case ARRAY: {
    int count_items = 0;
    for (Node *p = n->a; p; p = p->next) {
      expression(p, depth + 1);
      expect(p, n->a->type);
      count_items++;
    }
    n->type = sequence(n->a->type, count_items, n->t);
    n->op = MAKE;
    break;
  }
  case INDEX:
  case VIEW: {
    // Resolve bounds before checking a direct source so named constants
    // become numbers. MIR still evaluates the source before both bounds.
    if (n->b) {
      expression(n->b, depth + 1);
      expect(n->b, I64);
    }
    if (n->c) {
      expression(n->c, depth + 1);
      expect(n->c, I64);
    }
    if (n->a->op == ID)
      resolve_name(n->a, n);
    else
      expression(n->a, depth + 1);
    Layout *l = &layouts[n->a->type];
    if (n->op == INDEX) {
      if (n->a->type == LP_TEXT) {
        n->op = CODE;
        n->type = I64;
        break;
      }
      if (l->kind != ARRAY && l->kind != SLICE)
        FAIL(n->t, 324, "not indexable", "use an array");
      if ((l->kind == ARRAY && n->b->op == NUM && n->b->value >= l->count) ||
          (n->b->op == NEG && n->b->a->op == NUM && n->b->a->value))
        FAIL(n->t, 325, "index out of bounds", "use 0 <= index < len(array)");
      n->type = l->elem;
      break;
    }
    bool mut = n->policy == MUT;
    if (mut && n->a->type == LP_TEXT)
      FAIL(n->t, 421, "cannot edit text", "use a mutable array or buffer");
    if (n->a->type == LP_TEXT) {
      dynamic_text = true;
      n->op = SUB;
      n->type = LP_TEXT;
      break;
    }
    if (l->kind != ARRAY && l->kind != SLICE)
      FAIL(n->t, 328, "cannot slice this type", "use an array or slice");
    Node *root = n->a;
    while (root->op == FIELD || root->op == INDEX || root->op == VIEW)
      root = root->a;
    if (root->op != ID)
      FAIL(n->t, 406, "temporary slice source", "bind the source first");
    n->id = root->id;
    int64_t lo = !n->b ? 0 : n->b->op == NUM ? n->b->value : -1;
    int64_t hi = !n->c && l->kind == ARRAY ? l->count
                 : n->c && n->c->op == NUM ? n->c->value
                                           : -1;
    if ((lo >= 0 && hi >= 0 && lo > hi) ||
        (l->kind == ARRAY && (hi > l->count || lo > l->count)))
      FAIL(n->t, 329, "invalid slice range",
           "require 0 <= start <= end <= length");
    if (mut) {
      Node *src = lookup_access(root->t, n);
      writable(n, src);
      exclusive(src, locals, count, n);
      check_loan(src->id, true, n->t, n);
      for (Node *p = n->a; p != root; p = p->a)
        if (p->op == VIEW)
          FAIL(n->t, 422, "nested slice is read-only",
               "edit the source directly");
    }
    n->type = view_type(l->elem, n->t, mut);
    break;
  }
  case '?': {
    expression(n->a, depth + 1);
    Layout *src = &layouts[n->a->type], *dst = &layouts[current->type];
    if (!src->result)
      FAIL(n->t, 366, "expected Result before ?", "use ? on a Result value");
    if (!dst->result || dst->fields->next->type != src->fields->next->type)
      FAIL(n->t, 367, "incompatible error propagation",
           "return Result with the same error type or handle it with match");
    n->type = src->fields->type;
    n->origin = current->type;
    break;
  }
  case PACK_CASE: {
    Node *v = variant(n->type, n->t);
    if ((n->a != NULL) != (v->type != 0))
      FAIL(n->t, 355, "wrong variant payload",
           "check whether this variant takes a value");
    if (n->a) {
      expression(n->a, depth + 1);
      expect(n->a, v->type);
    }
    n->id = v->id;
    break;
  }
  case FIELD: {
    expression(n->a, depth + 1);
    Layout *l = &layouts[n->a->type];
    if (l->kind == CHOICE)
      FAIL(n->t, 356, "choice payload is protected",
           "use match to select a variant");
    Node *p = l->fields;
    while (p && !same(p->t, n->t))
      p = p->next;
    if (!p)
      FAIL(n->t, 320, "unknown field", "check record definition");
    n->type = p->type;
    n->id = p->id;
    break;
  }
  case CALL: {
    if (named(n->t, "Ok") || named(n->t, "Err")) {
      if (!n->type)
        n->type = current->type;
      if (!layouts[n->type].result || !n->a || n->a->next)
        FAIL(n->t, 368, "cannot infer Result",
             "use Result[T,E].Ok(value) or Result[T,E].Err(error)");
      n->op = PACK_CASE;

      expression(n, depth + 1);
      break;
    }
    if (named(n->t, "tag")) {
      if (!n->a || n->a->next)
        FAIL(n->t, 357, "tag needs one choice", "use tag(value)");
      expression(n->a, depth + 1);
      if (layouts[n->a->type].kind != CHOICE)
        FAIL(n->t, 358, "not a choice", "pass a choice to tag");
      n->op = CASE_TAG;
      n->type = I64;
      break;
    }
    if (named(n->t, "edit")) {
      Node *a = n->a;
      if (!a || a->next)
        FAIL(n->t, 346, "edit needs one source",
             "use edit(array) or edit(array[start:end])");
      if (a->op == VIEW) {
        n->a = a->a;
        n->b = a->b;
        n->c = a->c;
      }
      n->op = VIEW;
      n->policy = MUT;
      expression(n, depth + 1);
      break;
    }
    if (named(n->t, "borrow")) {
      if (!n->a || n->a->next || n->a->op != ID)
        FAIL(n->t, 332, "expected one source", "use borrow(buffer)");
      n->op = VIEW;
      expression(n, depth + 1);
      break;
    }
    if (named(n->t, "input")) {
      if (n->a)
        FAIL(n->t, 330, "input takes no arguments", "use input()");
      dynamic_text = true;
      n->op = LP_INPUT;
      n->type = LP_TEXT;
      break;
    }
    if (named(n->t, "bytes")) {
      if (!n->a || n->a->next)
        FAIL(n->t, 331, "bytes needs a text", "use bytes(text)");
      expression(n->a, depth + 1);
      expect(n->a, LP_TEXT);
      n->op = BYTES;
      n->type = I64;
      break;
    }
    if (named(n->t, "len")) {
      if (!n->a || n->a->next)
        FAIL(n->t, 326, "len takes one argument", "use len(array)");
      expression(n->a, depth + 1);
      if (n->a->type == LP_TEXT) {
        n->op = CHARS;
        n->type = I64;
        break;
      }
      if (layouts[n->a->type].kind != ARRAY &&
          layouts[n->a->type].kind != SLICE)
        FAIL(n->t, 327, "no length", "use len(array)");
      n->op = LENGTH;
      n->type = I64;
      break;
    }
    int rec = n->spec ? 0 : find_record(n->t);
    if (n->spec)
      for (int j = FIRST_TYPE; j < last_type; j++)
        if (layouts[j].spec == n->spec) {
          rec = j;
          break;
        }
    if (rec && layouts[rec].kind == CHOICE)
      FAIL(n->t, 359, "missing variant", "use Choice.Variant");
    if (rec) {
      Node *a = n->a, *p = layouts[rec].fields;
      for (; a && p; a = a->next, p = p->next) {
        expression(a, depth + 1);
        expect(a, p->type);
      }
      if (a || p)
        FAIL(n->t, 321, "field count mismatch",
             "supply every field in declaration order");
      n->op = MAKE;
      n->type = rec;
      break;
    }
    if (named(n->t, "read")) {
      if (n->a)
        FAIL(n->t, 306, "unexpected argument", "use read()");
      n->type = I64;
      n->id = -1;
      break;
    }
    Node *f = functions;
    while (f && (f->spec != n->spec || !same_global(f->t, n->t)))
      f = f->next;
    if (!f)
      FAIL(n->t, 307, "unknown task", "define the task in this file");
    if (f->abi == LP_EXTERN && !unsafe_depth)
      FAIL(n->t, 424, "foreign call outside unsafe",
           "verify the C contract and use an unsafe block");
    if (f->type == LP_VOID && !n->statement)
      FAIL(n->t, 380, "void has no value", "call it as a statement");
    n->abi = f->abi;
    n->id = f->id;
    n->type = f->type;
    int loan_base = loan_count;
    Node *arg = n->a, *p = f->a;
    // Only the standard scheduling wrappers may receive a task address.
    if ((named(f->t, "spawn") || named(f->t, "spawn_in") || named(f->t, "fork_in")) &&
        (!strcmp(files[f->t.unit], ROOT_PATH "/std/thread.larp") ||
         !strcmp(files[f->t.unit], ROOT_PATH "/std/async.larp"))) {
      Node *worker = functions;
      if (!arg || arg->op != ID)
        FAIL(n->t, 391, "invalid thread worker", "pass a task name");
      while (worker && (worker->spec || !same_global(worker->t, arg->t)))
        worker = worker->next;
      if (!worker || worker->abi || worker->type != I64 || !worker->a ||
          worker->a->next || worker->a->type != I64)
        FAIL(n->t, 391, "invalid thread worker",
             "pass a task worker(value: i64) -> i64");
      arg->op = WORKER;
      arg->type = I64;
      arg->id = worker->id;
      arg = arg->next;
      p = p->next;
    }
    for (; arg && p; arg = arg->next, p = p->next) {
      expression(arg, depth + 1);
      expect(arg, p->type);
      if (layouts[arg->type].kind == SLICE) {
        bool mut = layouts[arg->type].mutable_view;
        if (mut && arg->op == ID)
          exclusive(lookup(arg->t), locals, count, NULL);
        check_loan(arg->id, mut, arg->t, arg);
        loans[loan_count++] = arg;
      }
    }
    loan_count = loan_base;
    if (p || arg)
      FAIL(n->t, 308, "argument count mismatch", "check task signature");
    break;
  }
  default:
    expression(n->a, depth + 1);
    if (n->b) {
      expression(n->b, depth + 1);
      binary(n);
      if (n->op == CONCAT)
        dynamic_text = true;
    } else if (n->op == '&') {
      writable(n, lookup(n->a->t));
      expect(n->a, I64);
      n->type = PTR;
    } else if (n->op == DEREF) {
      access_ptr(n, unsafe_depth);
      expect(n->a, PTR);
      n->type = I64;
    } else {
      n->type = n->op == '!' ? LP_BOOL : I64;
      expect(n->a, n->type);
    }
  }
}
static bool resource_name(Token t) {
  return named(t, "allocator") || named(t, "heap") || named(t, "move") ||
         named(t, "arena") || named(t, "alloc");
}
// Resource-producing operations are complete initializers only. No temporary
// owner can be lost inside an expression or duplicated by a value copy.
static void initialize(Node *n) {
  Node *first = n->a;
  if (!first)
    FAIL(n->t, 333, "missing resource argument", "provide a size or an owner");
  if (named(n->t, "heap") && n->spec) {
    int elem = n->type;
    Node *initial = first->next;
    if ((initial && initial->next) || (!initial && layouts[elem].has_text))
      FAIL(n->t, 349, "invalid heap initializer",
           "provide an initial value for elements containing text");
    first->next = NULL;
    expression(first, 0);
    expect(first, I64);
    if (initial) {
      expression(initial, 0);
      expect(initial, elem);
    }
    n->b = initial;
    n->op = NEW_BUF;
    n->type = resource_type(BUF_TYPE, elem, n->t);
    return;
  }
  if (named(n->t, "allocator")) {
    Node *callback = first->next;
    if (!callback || callback->next || callback->op != ID)
      FAIL(n->t, 344, "invalid allocator",
           "use allocator(capacity, placementTask)");
    first->next = NULL;
    expression(first, 0);
    expect(first, I64);
    Node *f = functions;
    while (f && (f->spec || !same_global(f->t, callback->t)))
      f = f->next;
    int map = slice_type(I64, n->t);
    if (!f || f->type != I64 || !f->a || f->a->type != map || !f->a->next ||
        f->a->next->type != I64 || f->a->next->next)
      FAIL(callback->t, 345, "invalid placement task",
           "expected task choose(used: []i64, count: i64) -> i64");
    n->type = resource_type(POOL_TYPE, n->spec ? n->type : I64, n->t);
    n->op = NEW_POOL;
    n->policy = f->id;
    return;
  }
  if (named(n->t, "alloc")) {
    if (first->op != ID || !first->next ||
        (first->next->next && first->next->next->next))
      FAIL(n->t, 334, "invalid allocation", "use alloc(owner, count[, initial])");
    expression(first, 0);
    Layout *owner = &layouts[first->type];
    if (owner->storage != POOL_TYPE && owner->storage != ARENA_TYPE)
      FAIL(first->t, 334, "invalid allocator", "use an arena or pool");
    n->b = first->next;
    n->c = n->b->next;
    first->next = n->b->next = NULL;
    expression(n->b, 0);
    expect(n->b, I64);
    if (n->c) {
      expression(n->c, 0);
      expect(n->c, owner->elem);
    } else if (layouts[owner->elem].has_text)
      FAIL(n->t, 349, "missing initializer",
           "provide an initial value for elements containing text");
    if (owner->storage == POOL_TYPE) {
      n->op = CLAIM;
      n->type = resource_type(LEASE_TYPE, owner->elem, n->t);
      n->origin = first->id;
      n->policy = lookup(first->t)->policy;
      n->value = slice_type(I64, n->t);
    } else {
      n->op = CARVE;
      n->type = resource_type(REGION_TYPE, owner->elem, n->t);
    }
    return;
  }
  if (first->next)
    FAIL(n->t, 335, "too many arguments", "provide one size or owner");
  expression(first, 0);
  if (named(n->t, "move")) {
    if (first->op != ID)
      FAIL(n->t, 414, "expected owner name", "use move(owner)");
    Node *src = lookup(first->t);
    n->origin = src->origin;
    n->policy = src->policy;
    consume(src, locals, count);
    n->op = TRANSFER;
    n->type = first->type;
    return;
  }
  expect(first, I64);
  bool arena = named(n->t, "arena");
  n->op = arena ? NEW_ARENA : NEW_BUF;
  n->type = resource_type(arena ? ARENA_TYPE : BUF_TYPE,
                          n->spec ? n->type : I64, n->t);
}
static bool statements(Node *n);
typedef struct {
  int count;
  unsigned char *entry, *exits;
} LoopState;
static LoopState loop;

// Each arm starts from the same incoming state. Returning arms have no
// successor. A loop back edge must preserve all owners from outside the loop.
static bool branch(Node *n) {
  const int size = count;
  unsigned char *snapshot = malloc((size_t)size * (n->op == CYCLE ? 3 : 2) + 1);
  if (!snapshot)
    FAIL(n->t, 347, "out of compiler memory", "reduce nesting");
  unsigned char *left = snapshot + size;
  for (int i = 0; i < size; i++)
    snapshot[i] = locals[i]->life;
  LoopState parent = loop;
  if (n->op == CYCLE) {
    loop = (LoopState){size, snapshot, left + size};
    // The test may fail before the loop body runs.
    memcpy(loop.exits, snapshot, (size_t)size);
  }
  bool stop_left = statements(n->b);
  for (int i = 0; i < size; i++) {
    left[i] = locals[i]->life;
    locals[i]->life = snapshot[i];
    if (n->op == CYCLE && !stop_left && left[i] != snapshot[i]) {
      free(snapshot);
      FAIL(n->t, 423, "loop would consume an outer owner",
           "create the owner in the loop or exit with break or give after consuming it");
    }
  }
  if (n->op == CYCLE) {
    for (int i = 0; i < size; ++i)
      locals[i]->life = loop.exits[i];
    loop = parent;
    free(snapshot);
    return false;
  }
  bool stop_right = statements(n->c);
  if (!stop_left)
    for (int i = 0; i < size; i++) {
      if (stop_right)
        locals[i]->life = left[i];
      else if (left[i] != locals[i]->life)
        locals[i]->life = MAYBE_CONSUMED;
    }
  free(snapshot);
  return stop_left && stop_right;
}
static bool match_arms(Node *n) {
  Layout *l = &layouts[n->a->type];
  if (l->kind != CHOICE)
    FAIL(n->t, 360, "match requires a choice", "use when for a boolean");
  int size = count, covered = 0;
  bool wildcard = false, falls = false;
  unsigned char *before = calloc(1, (size_t)size * 2 + l->count);
  if (!before)
    FAIL(n->t, 347, "out of compiler memory", "reduce nesting");
  unsigned char *after = before + size, *seen = after + size;
  for (int i = 0; i < size; i++)
    before[i] = locals[i]->life;
  for (Node *arm = n->b; arm; arm = arm->next) {
    if (named(arm->t, "_")) {
      if (arm->next || arm->a || covered == l->count)
        FAIL(arm->t, 361, "invalid wildcard",
             "place one _ last for remaining variants");
      wildcard = true;
      arm->id = -1;
    } else {
      Node *v = variant(n->a->type, arm->t);
      if (seen[v->id])
        FAIL(arm->t, 362, "duplicate match arm", "handle this variant once");
      seen[v->id] = 1;
      covered++;
      arm->id = v->id;
      if ((arm->a != NULL) != (v->type != 0))
        FAIL(arm->t, 363, "pattern payload mismatch",
             "bind payload as Variant(name) or Variant(_)");
      if (arm->a) {
        if (named(arm->a->t, "_"))
          arm->a = NULL;
        else {
          arm->a->type = v->type;
          declare(arm->a);
        }
      }
    }
    bool stop = statements(arm->b);
    count = size;
    for (int i = 0; i < size; i++) {
      unsigned char state = locals[i]->life;
      if (!stop)
        after[i] = falls && after[i] != state ? MAYBE_CONSUMED : state;
      locals[i]->life = before[i];
    }
    if (!stop)
      falls = true;
  }
  if (!wildcard && covered != l->count)
    FAIL(n->t, 364, "incomplete match", "cover every variant or add a final _");
  if (falls)
    for (int i = 0; i < size; i++)
      locals[i]->life = after[i];
  free(before);
  return !falls;
}
static bool statements(Node *n) {
  int base = count;
  bool done = false;
  for (; n; n = n->next) {
    if (done)
      FAIL(n->t, 309, "unreachable statement", "remove code after give, break or continue");
    if (n->op == DISCARD)
      n->a->statement = true;
    if (n->op == LP_CONST) {
      n->life = LIVE;
      declare(n);
      continue;
    }
    if ((n->op == BIND || n->op == VARY) && n->a->op == CALL &&
        layouts[n->type].result &&
        (named(n->a->t, "Ok") || named(n->a->t, "Err")))
      n->a->type = n->type;
    if ((n->op == BIND || n->op == VARY) && n->a->op == CALL &&
        resource_name(n->a->t))
      initialize(n->a);
    else if (n->a)
      expression(n->a, 0);
    switch (n->op) {
    case LP_BREAK:
    case LP_CONTINUE:
      if (!loop.entry)
        FAIL(n->t, 432, "loop control outside cycle",
             "use break or continue inside a cycle in this task");
      for (int i = 0; i < loop.count; ++i) {
        if (locals[i]->life == loop.entry[i])
          continue;
        if (n->op == LP_CONTINUE)
          FAIL(n->t, 423, "loop would consume an outer owner",
               "create the owner in the loop or exit with break or give after consuming it");
        loop.exits[i] = MAYBE_CONSUMED;
      }
      done = true;
      break;
    case DISCARD:
      if (n->a->op != CALL || n->a->abi != LP_EXTERN)
        FAIL(n->t, 381, "unused expression", "bind or handle the result");
      break;
    case LP_MATCH:
      done = match_arms(n);
      break;
    case LP_FREE: {
      if (n->a->op != ID)
        FAIL(n->t, 415, "invalid release", "use free(owner)");
      consume(lookup(n->a->t), locals, count);
      break;
    }
    case BIND:
    case VARY:
      if (n->type)
        expect(n->a, n->type);
      n->type = n->a->type;
      n->origin = n->a->origin;
      n->policy = n->a->policy;
      declare(n);
      break;
    case STORE:
    case SET: {
      if (n->b)
        expression(n->b, 0);
      Node *v = lookup_access(n->t, n->b);
      n->id = v->id;
      if (n->op == SET) {
        writable(n, v);
        if ((resource(v->type) || layouts[v->type].mutable_view) && !n->b)
          FAIL(n->t, 416, "cannot overwrite owner",
               "write an element or move to a new name");
        exclusive(v, locals, count, n->b);
        for (Node *p = n->b; p && p->op != ID; p = p->a)
          if (p->op == VIEW || p->op == '?')
            FAIL(p->t, 408, "read-only slice",
                 "write to the source outside the borrow");
        for (Node *p = n->b; p && p->op != ID; p = p->a)
          if (p->op == CODE || p->op == SUB)
            FAIL(p->t, 409, "immutable text", "assign a new text value");
        expect(n->a, n->b ? n->b->type : v->type);
      } else {
        access_ptr(n, unsafe_depth);
        expect(v, PTR);
        expect(n->a, I64);
      }
      break;
    }
    case GIVE:
      expect(n->a, current->type);
      done = true;
      break;
    case SHOW:
      if (resource(n->a->type) || n->a->type >= FIRST_TYPE)
        FAIL(n->t, 322, "cannot print aggregate", "select a scalar field");
      if (n->a->type == PTR)
        FAIL(n->t, 310, "cannot show pointer", "show its value inside unsafe");
      break;
    case UNSAFE:
      unsafe_depth++;
      done = statements(n->b);
      unsafe_depth--;
      break;
    case WHEN:
    case CYCLE: {
      expect(n->a, LP_BOOL);
      done = branch(n);
      break;
    }
    }
  }
  count = base;
  return done;
}
bool builtin(Token t) {
  return named(t, "Ok") || named(t, "Err") || named(t, "Result") ||
         named(t, "tag") || named(t, "edit") || resource_name(t) ||
         named(t, "borrow") || named(t, "bytes") || named(t, "input") ||
         named(t, "len") || named(t, "read");
}
Node *analyze(Node *list) { return analyze_unit(list, false); }
Node *analyze_unit(Node *list, bool library) {
  loop = (LoopState){0};
  if (!list && !library)
    FAIL(tokens[0], 313, "missing entry point", "define task main() -> i64");
  dynamic_text = escaping_text = false;
  loan_count = 0;
  for (int j = FIRST_TYPE; j < last_type; j++)
    if (layouts[j].kind == REC && builtin(layouts[j].name))
      FAIL(layouts[j].name, 336, "reserved constructor", "rename the record");
  functions = list;
  Node *main_task = NULL;
  int index = 0;
  for (Node *f = list; f; f = f->next) {
    f->id = index++;
    if (f->abi) {
      // Only these runtime imports return validated, region-safe text.
      bool arg = named(f->t, "lp_arg") || named(f->t, "lp_rune") ||
                 named(f->t, "lp_udp_receive") || named(f->t, "lp_sqlite_text") ||
                 named(f->t, "lp_stream_line") || named(f->t, "lp_aio_take");
      bool input = f->abi == LP_EXTERN && f->type == LP_TEXT &&
                   (arg || named(f->t, "lp_read_text") || named(f->t, "lp_http_get") ||
                    named(f->t, "lp_resolve")) && f->a &&
                   f->a->type == (arg ? I64 : LP_TEXT) && !f->a->narrow &&
                   f->a->next && f->a->next->type == PTR && !f->a->next->next;
      if (f->abi == LP_EXTERN && f->type == LP_TEXT && named(f->t, "lp_http_request")) {
        Node *p = f->a;
        int fields = 0;
        while (p && p->type == LP_TEXT) {
          ++fields;
          p = p->next;
        }
        input = fields == 4 && p && p->type == PTR && !p->next;
      }
      if (input)
        dynamic_text = true;
      else if (named(f->t, "main") ||
               (f->t.len >= 3 && !memcmp(source + f->t.pos, "lp_", 3)))
        FAIL(f->t, 382, "reserved C symbol", "avoid main and lp_ names");
      if (!input && f->type != I64 && f->type != LP_VOID)
        FAIL(f->t, 383, "unsupported C result",
             "use i64, c_int or imported void");
      for (Node *p = f->a; p; p = p->next)
        if (p->type != I64 && p->type != PTR && p->type != LP_TEXT)
          FAIL(p->t, 384, "unsupported C parameter",
               "use i64, c_int, text or *i64");
      for (Node *g = list; g != f; g = g->next)
        if (g->abi && same(g->t, f->t))
          FAIL(f->t, 385, "duplicate C symbol",
               "share one declaration through a module");
    }
    if (builtin(f->t) || find_record(f->t))
      FAIL(f->t, 311, "reserved task", "choose a non-builtin name");
    for (Node *g = list; g != f; g = g->next)
      if (f->spec == g->spec && same_global(f->t, g->t))
        FAIL(f->t, 312, "duplicate task", "rename task");
    if (f->type == PTR || layouts[f->type].kind == SLICE)
      FAIL(f->t, 404, "pointer escape", "return a value");
    if (f->t.unit == 0 && !f->spec && named(f->t, "main"))
      main_task = f;
  }
  if (!library && (!main_task || main_task->a || main_task->type != I64))
    FAIL(list->t, 313, "invalid entry point", "define task main() -> i64");
  for (current = list; current; current = current->next) {
    count = slots = unsafe_depth = 0;
    for (Node *p = current->a; p; p = p->next) {
      Layout *l = &layouts[p->type];
      if (l->mutable_view && layouts[l->elem].has_text)
        escaping_text = current->writes_text = true;
      declare(p);
    }
    if (current->abi == LP_EXTERN)
      continue;
    if (!statements(current->b))
      FAIL(current->t, 314, "missing return", "give a value on every path");
    current->value = slots;
  }
  return main_task;
}
