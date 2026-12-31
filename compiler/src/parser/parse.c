#include "lp.h"
static int at, depth;
static Token cur(void) { return tokens[at]; }
static bool eat(int k) {
  if (cur().k != k)
    return false;
  at++;
  return true;
}
static Token need(int k, const char *hint) {
  Token t = cur();
  if (!eat(k))
    FAIL(t, 202, "unexpected token", hint);
  return t;
}
static void enter(void) {
  if (++depth > 128)
    FAIL(cur(), 203, "nesting too deep", "extract a task");
}
// Generic declarations retain a token span. Reparse each concrete instance
// in its own type environment, sharing the normal AST and layout checks.
enum { MAX_ARGS = 8, MAX_SPECS = 2048 };
typedef struct {
  Token name, params[MAX_ARGS];
  int arity, start, kind;
} Template;
typedef struct {
  Token name;
  int args[MAX_ARGS], arity, record;
  bool required, done;
} Instance;
static Template defs[MAX_SPECS], *scope;
static Instance specs[MAX_SPECS], *env;
static int definitions, instances;
static bool validating;
static Node *expr(int min);
static int type(void);
static void fields(int id);
static Template *definition(Token name) {
  for (int i = 0; i < definitions; i++)
    if (same_global(defs[i].name, name))
      return &defs[i];
  return NULL;
}
static Template *register_name(Token name, int kind) {
  if (builtin(name) || constant(name))
    FAIL(name, kind == RECORD ? 336 : 311, "reserved name",
         "choose a non-builtin name");
  if (definition(name))
    FAIL(name, kind == RECORD ? 319 : 312, "duplicate declaration",
         "choose a unique name");
  if (definitions == MAX_SPECS)
    FAIL(name, 337, "declaration limit", "split input");
  Template *d = &defs[definitions++];
  *d = (Template){.name = name, .kind = kind};
  if (eat('[')) {
    do {
      if (d->arity == MAX_ARGS)
        FAIL(cur(), 338, "too many parameters",
             "use up to eight type parameters");
      Token p = need(ID, "expected type parameter");
      for (int j = 0; j < d->arity; j++)
        if (same(p, d->params[j]))
          FAIL(p, 339, "duplicate type parameter", "rename parameter");
      d->params[d->arity++] = p;
    } while (eat(','));
    need(']', "close type parameters");
  }
  d->start = at;
  return d;
}
static int arguments(Token name) {
  enter();
  if (name.len == 6 && !memcmp(source + name.pos, "Result", 6))
    name.unit = 0;
  Instance key = {.name = name};
  need('[', "expected type arguments");
  do {
    if (key.arity == MAX_ARGS)
      FAIL(name, 338, "too many type arguments", "use up to eight");
    int arg = type();
    plain(arg, name);
    key.args[key.arity++] = arg;
  } while (eat(','));
  need(']', "close type arguments");
  depth--;
  for (int i = 1; i <= instances; i++)
    if (same_global(name, specs[i].name) &&
        !memcmp(key.args, specs[i].args, sizeof key.args))
      return i;
  if (instances + 1 == MAX_SPECS)
    FAIL(name, 340, "specialization limit", "check recursive type arguments");
  specs[++instances] = key;
  return instances;
}
static bool result_name(Token t) {
  return t.len == 6 && !memcmp(source + t.pos, "Result", 6);
}
static int concrete_record(int key) {
  Instance *s = &specs[key];
  if (result_name(s->name)) {
    if (s->arity != 2)
      FAIL(s->name, 365, "Result expects two types",
           "use Result[Value, Error]");
    if (!s->record) {
      int id = new_type(CHOICE, s->name);
      layouts[id].spec = key;
      layouts[id].result = true;
      for (int j = 0; j < 2; j++) {
        Node *v = node(PACK_CASE, s->name);
        v->type = s->args[j];
        add_variant(id, v);
      }
      s->record = id;
    }
    return s->record;
  }
  Template *d = definition(s->name);
  if (!d || (d->kind != RECORD && d->kind != CHOICE) || d->arity != s->arity)
    FAIL(s->name, 341, "invalid record specialization",
         "check type name and argument count");
  if (s->record < 0)
    FAIL(s->name, 342, "recursive inline type", "remove recursive field");
  if (s->record)
    return s->record;
  enter();
  s->record = -1;
  Template *prev = scope;
  Instance *saved = env;
  int resume = at;
  scope = d;
  env = s;
  at = d->start;
  int id = new_type(0, d->name);
  layouts[id].spec = key;
  fields(id);
  s->record = id;
  at = resume;
  scope = prev;
  env = saved;
  depth--;
  return id;
}
static int type(void) {
  if (eat(MUT)) {
    Token t = tokens[at - 1];
    need('[', "expected mut []T");
    need(']', "expected mut []T");
    enter();
    int elem = type();
    depth--;
    return view_type(elem, t, true);
  }
  if (eat('[')) {
    enter();
    if (eat(']')) {
      int elem = type();
      depth--;
      return slice_type(elem, tokens[at - 1]);
    }
    int elem = type();
    need(';', "expected ; length");
    Node *bound = expr(1);
    Token t = bound->t;
    evaluate(bound, 0);
    expect(bound, I64);
    int count =
        bound->value > 0 && bound->value <= 65536 ? (int)bound->value : 0;
    need(']', "close array type");
    depth--;
    return sequence(elem, count, t);
  }
  if (eat(LP_TEXT))
    return LP_TEXT;
  if (eat(I64))
    return I64;
  if (eat(LP_BOOL))
    return LP_BOOL;
  if (cur().k == ID || cur().k == QUAL_ID) {
    if (scope && cur().k == ID)
      for (int j = 0; j < scope->arity; j++)
        if (same(cur(), scope->params[j])) {
          at++;
          return env->args[j];
        }
    if (tokens[at + 1].k == '[') {
      Token name = tokens[at++];
      return concrete_record(arguments(name));
    }
    int id = find_record(cur());
    if (!id)
      FAIL(cur(), 318, "unknown type", "declare record before use");
    at++;
    return id;
  }
  need('*', "expected i64, bool or *i64");
  need(I64, "only *i64 supported");
  return PTR;
}
static Node *expr(int min);
static Node *atom(void) {
  Token t = cur();
  Node *n;
  if (eat('[')) {
    n = node(ARRAY, t);
    Node **tail = &n->a;
    do {
      *tail = expr(1);
      tail = &(*tail)->next;
    } while (eat(','));
    need(']', "close array");
    return n;
  }
  if (eat('(')) {
    n = expr(1);
    need(')', "close expression");
    return n;
  }
  if (eat('-') || eat('!') || eat('*') || eat('&') || eat('~')) {
    n = node(t.k == '-' ? NEG : t.k == '*' ? DEREF : t.k, t);
    n->a = t.k == '&' ? node(ID, need(ID, "expected variable")) : expr(8);
    return n;
  }
  if (eat(STR) || eat(NUM) || eat(TRUE_L) || eat(FALSE_L))
    return node(t.k, t);
  if (!eat(QUAL_ID))
    need(ID, "expected expression");
  Template *decl = definition(t);
  if ((result_name(t) || (decl && decl->kind == CHOICE)) &&
      (cur().k == '.' || cur().k == '[')) {
    int id = cur().k == '[' ? concrete_record(arguments(t)) : find_record(t);
    if (!id)
      FAIL(t, 353, "missing type arguments", "supply the choice parameters");
    need('.', "select a variant");
    Node *c = node(PACK_CASE, need(ID, "expected variant"));
    c->type = id;
    if (eat('(')) {
      if (!eat(')')) {
        c->a = expr(1);
        need(')', "close variant payload");
      }
    }
    return c;
  }
  int spec = 0, storage_elem = 0;
  if (cur().k == '[') {
    int nesting = 1, j = at + 1;
    while (tokens[j].k != END && nesting) {
      nesting += (tokens[j].k == '[') - (tokens[j].k == ']');
      j++;
    }
    if (!nesting && tokens[j].k == '(') {
      int key = arguments(t);
      Template *d = definition(t);
      if ((t.len == 4 && !memcmp(source + t.pos, "heap", 4)) ||
          (t.len == 5 && !memcmp(source + t.pos, "arena", 5)) ||
          (t.len == 9 && !memcmp(source + t.pos, "allocator", 9))) {
        if (specs[key].arity != 1)
          FAIL(t, 348, "invalid storage specialization",
               "provide exactly one element type");
        storage_elem = specs[key].args[0];
      } else if (d && d->kind == RECORD)
        concrete_record(key);
      else if (!validating)
        specs[key].required = true;
      spec = key;
    }
  }
  if (!eat('('))
    return node(ID, t);
  n = node(CALL, t);
  n->spec = spec;
  n->type = storage_elem;
  Node **tail = &n->a;
  if (!eat(')')) {
    do {
      *tail = expr(1);
      tail = &(*tail)->next;
    } while (eat(','));
    need(')', "close argument list");
  }
  return n;
}
static Node *postfix(Node *base) {
  while (cur().k == '.' || cur().k == '[' || cur().k == '?') {
    if (eat('?')) {
      Node *q = node('?', tokens[at - 1]);
      q->a = base;
      base = q;
      continue;
    }
    if (eat('[')) {
      Node *idx = node(INDEX, tokens[at - 1]);
      idx->a = base;
      if (cur().k != ':')
        idx->b = expr(1);
      if (eat(':')) {
        idx->op = VIEW;
        if (cur().k != ']')
          idx->c = expr(1);
      }
      need(']', "close index");
      base = idx;
      continue;
    }
    at++;
    Node *n = node(FIELD, need(ID, "expected field name"));
    n->a = base;
    base = n;
  }
  return base;
}
static int priority(int k) {
  if (k == '*' || k == '/' || k == '%')
    return 7;
  if (k == '+' || k == '-')
    return 6;
  if (k == LP_SHL || k == LP_SHR) return 5;
  if (k == '&') return 4;
  if (k == '^') return 3;
  if (k == '|') return 2;
  return k == '<' || k == '>' || (k >= EQ && k <= GE);
}
static Node *expr(int min) {
  enter();
  Node *left = postfix(atom());
  while (priority(cur().k) >= min) {
    Token t = tokens[at++];
    int p = priority(t.k);
    Node *n = node(t.k == '&' ? LP_BIT_AND : t.k, t);
    n->a = left;
    n->b = expr(p + 1);
    left = n;
    if (p == 1)
      break;
  }
  depth--;
  return left;
}
static Node *parse_constant(bool global) {
  Node *d = node(LP_CONST, need(ID, "expected constant name"));
  if (eat(':')) {
    if (cur().k != I64 && cur().k != LP_BOOL && cur().k != LP_TEXT)
      FAIL(cur(), 377, "unsupported constant type", "use i64, bool or text");
    d->type = tokens[at++].k;
  }
  need('=', "initialize the constant");
  d->a = expr(1);
  need(';', "terminate constant");
  add_constant(d, global);
  return d;
}
static Node *block(void) {
  int saved = const_scope();
  enter();
  need('{', "open block with {");
  Node *list = NULL, **tail = &list;
  while (!eat('}')) {
    Token t = cur();
    Node *n;
    if (eat(LP_CONST))
      n = parse_constant(false);
    else if (t.k == ID && tokens[at + 1].k == ';' &&
             ((t.len == 5 && !memcmp(source + t.pos, "break", 5)) ||
              (t.len == 8 && !memcmp(source + t.pos, "continue", 8)))) {
      n = node(t.len == 5 ? LP_BREAK : LP_CONTINUE, t);
      at += 2;
    } else if (eat(LP_MATCH)) {
      n = node(LP_MATCH, t);
      n->a = expr(1);
      need('{', "expected match arms");
      Node **arm = &n->b;
      do {
        Node *p = node(LP_MATCH, need(ID, "expected variant or _"));
        if (eat('(')) {
          p->a = node(BIND, need(ID, "bind the payload or use _"));
          need(')', "close pattern");
        }
        p->b = block();
        *arm = p;
        arm = &p->next;
      } while (!eat('}'));
    } else if (eat(WHEN) || eat(CYCLE) || eat(UNSAFE)) {
      n = node(t.k, t);
      if (t.k != UNSAFE)
        n->a = expr(1);
      n->b = block();
      if (t.k == WHEN && eat(ELSE))
        n->c = block();
    } else {
      if (eat(BIND) || eat(VARY)) {
        n = node(t.k, need(ID, "expected binding name"));
        if (eat(':'))
          n->type = type();
        need('=', "initialize with =");
      } else if ((t.k == ID || t.k == QUAL_ID) && tokens[at + 1].k == '(')
        n = node(DISCARD, t);
      else if (eat(GIVE) || eat(SHOW) || eat(LP_FREE))
        n = node(t.k, t);
      else {
        int op = eat('*') ? STORE : SET;
        n = node(op, need(ID, "expected statement or }"));
        if (op == SET && (cur().k == '.' || cur().k == '['))
          n->b = postfix(node(ID, n->t));
        need(SET, "assign with <-");
      }
      n->a = expr(1);
      need(';', "terminate statement with ;");
    }
    *tail = n;
    tail = &n->next;
  }
  end_constants(saved);
  depth--;
  return list;
}
static void fields(int id) {
  need('{', "expected fields or variants");
  if (scope->kind == CHOICE) {
    do {
      Node *v = node(PACK_CASE, need(ID, "expected variant name"));
      if (eat('(')) {
        v->type = type();
        need(')', "close payload type");
      }
      add_variant(id, v);
      need(';', "terminate variant with ;");
    } while (!eat('}'));
    layouts[id].kind = CHOICE;
    return;
  }
  do {
    Node *field = node(FIELD, need(ID, "expected field"));
    need(':', "supply field type");
    field->type = type();
    add_member(id, field);
    need(';', "terminate field with ;");
  } while (!eat('}'));
  layouts[id].kind = REC;
}
static Node *task(Token name, int spec, int abi) {
  Node *f = node(TASK, name);
  f->spec = spec;
  f->abi = abi;
  need('(', "expected parameter list");
  Node **param = &f->a;
  if (!eat(')')) {
    do {
      Node *p = node(BIND, need(ID, "expected parameter"));
      need(':', "specify type");
      if (abi && eat(C_INT)) {
        p->type = I64;
        p->narrow = true;
      } else
        p->type = type();
      *param = p;
      param = &p->next;
    } while (eat(','));
    need(')', "close parameter list");
  }
  need(ARROW, "specify result with ->");
  if (abi == LP_EXTERN && eat(LP_VOID))
    f->type = LP_VOID;
  else if (abi && eat(C_INT)) {
    f->type = I64;
    f->narrow = true;
  } else
    f->type = type();
  if (abi == LP_EXTERN)
    need(';', "terminate extern task");
  else
    f->b = block();
  return f;
}
Node *parse(void) {
  reset_tree();
  reset_constants();
  at = depth = definitions = instances = 0;
  scope = NULL;
  env = NULL;
  validating = false;
  last_type = FIRST_TYPE;
  layouts[LP_TEXT].has_text = true;
  Instance syntax = {.args = {I64, I64, I64, I64, I64, I64, I64, I64}};
  Node *list = NULL, **tail = &list;
  while (eat(LP_CONST))
    parse_constant(true);
  resolve_constants();
  while (eat(RECORD) || eat(CHOICE)) {
    int kind = tokens[at - 1].k;
    Token name = need(ID, "expected record name");
    scope = register_name(name, kind);
    env = &syntax;
    int keep = instances;
    int id = new_type(0, name);
    fields(id);
    // The syntax pass must not emit a layout for the temporary type bindings.
    if (scope->arity) {
      last_type = id;
      instances = keep;
    }
  }
  if (cur().k == END)
    return NULL;
  do {
    int abi = cur().k == LP_EXTERN || cur().k == LP_EXPORT ? tokens[at++].k : 0;
    if (!abi)
      need(TASK, "start with task");
    Token name = need(ID, "expected task name");
    scope = register_name(name, TASK);
    env = &syntax;
    validating = scope->arity != 0;
    int keep = instances, types = last_type;
    if (abi && scope->arity)
      FAIL(name, 379, "generic C symbol", "use a concrete ABI signature");
    Node *f = task(name, 0, abi);
    if (validating) {
      last_type = types;
      instances = keep;
    } else {
      *tail = f;
      tail = &f->next;
    }
  } while (cur().k != END);
  validating = false;
  if (!list)
    return NULL;
  // Tasks can discover further instances, including recursive calls.
  for (;;) {
    int i = 1;
    while (i <= instances && (!specs[i].required || specs[i].done))
      i++;
    if (i > instances)
      break;
    env = &specs[i];
    scope = definition(env->name);
    if (!scope || scope->kind != TASK || scope->arity != env->arity)
      FAIL(env->name, 343, "invalid task specialization",
           "check name and type argument count");
    env->done = true;
    at = scope->start;
    *tail = task(scope->name, i, 0);
    tail = &(*tail)->next;
  }
  return list;
}
