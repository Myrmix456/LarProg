#include "lp.h"
Inst ir[LIMIT * 6];
int length;
static int labels;
static int emit(int op, int x, int y, int z, int type) {
  if (length >= LIMIT * 6)
    FAIL(tokens[0], 204, "MIR limit", "split input");
  int i = length++;
  ir[i] = (Inst){.op = op, .x = x, .y = y, .z = z, .type = type};
  return i;
}
static int address(Node *n);
static void return_value(int v);
static int value(Node *n) {
  int k = n->op;
  if (k == NUM || k == TRUE_L || k == FALSE_L) {
    int i = emit(NUM, 0, 0, 0, n->type);
    ir[i].num = n->value;
    return i;
  }
  if (k == '?') {
    int src = value(n->a), ok = ++labels, err = ++labels;
    int tag = emit(FIELD, src, 0, 0, I64);
    int zero = emit(NUM, 0, 0, 0, I64);
    int test = emit(EQ, tag, zero, 0, LP_BOOL);
    emit(BR, test, ok, err, 0);
    emit(LABEL, err, 0, 0, 0);
    int et = layouts[n->origin].fields->next->type;
    int failure = emit(UNPACK_CASE, src, 1, 0, et);
    return_value(emit(PACK_CASE, failure, 1, 0, n->origin));
    emit(LABEL, ok, 0, 0, 0);
    return emit(UNPACK_CASE, src, 0, 0, n->type);
  }
  if (k == PACK_CASE)
    return emit(PACK_CASE, n->a ? value(n->a) : 0, n->id, 0, n->type);
  if (k == CASE_TAG)
    return emit(FIELD, value(n->a), 0, 0, I64);
  if (k == TRANSFER)
    return value(n->a);
  if (k == STR) {
    int pos = n->value ? (int)n->value : n->t.pos + 1;
    return emit(STR, pos, (int)strlen(strings + pos), 0, LP_TEXT);
  }
  if (k == LP_INPUT)
    return emit(LP_INPUT, 0, 0, 0, LP_TEXT);
  if (k == SUB) {
    int src = value(n->a);
    int lo = n->b ? value(n->b) : emit(NUM, 0, 0, 0, I64);
    int hi = n->c ? value(n->c) : emit(CHARS, src, 0, 0, I64);
    return emit(SUB, src, lo, hi, LP_TEXT);
  }
  if (k == VIEW) {
    int base = layouts[n->a->type].kind == ARRAY ? address(n->a) : value(n->a);
    int lo = n->b ? value(n->b) : emit(NUM, 0, 0, 0, I64);
    int hi = n->c ? value(n->c) : 0;
    return emit(VIEW, base, lo, hi, n->type);
  }
  if (k == INDEX)
    return emit(READ_AT, address(n), 0, 0, n->type);
  if (k == LENGTH) {
    if (layouts[n->a->type].kind == SLICE)
      return emit(MEASURE, value(n->a), 0, 0, I64);
    value(n->a);
    int i = emit(NUM, 0, 0, 0, I64);
    ir[i].num = layouts[n->a->type].count;
    return i;
  }
  if (k == MAKE) {
    int obj = 0, j = 0;
    for (Node *p = n->a; p; p = p->next) {
      int v = value(p);
      obj = emit(PART, obj, v, j++, n->type);
    }
    return obj;
  }
  if (k == FIELD)
    return emit(FIELD, value(n->a), n->id, 0, n->type);
  if (k == CALL) {
    int first = 0, *tail = &first;
    for (Node *a = n->a; a; a = a->next) {
      int v = value(a);
      *tail = v;
      tail = &ir[v].next;
    }
    return emit(CALL, n->id, first, 0, n->type);
  }
  if (k == ID || k == WORKER)
    return emit(k, n->id, 0, 0, n->type);
  if (k == '&')
    return emit('&', n->a->id, 0, 0, PTR);
  int a = value(n->a);
  int b = n->b ? value(n->b) : 0;
  if (k == NEW_BUF && b)
    b = emit(MATERIALIZE, b, 0, 0, n->b->type);
  int initial = 0;
  if ((k == CLAIM || k == CARVE) && n->c)
    initial = emit(MATERIALIZE, value(n->c), 0, 0, n->c->type);
  int i = emit(k, a, b, n->policy, n->type);
  ir[i].initial = initial;
  if (k == CLAIM)
    ir[i].num = n->value;
  return i;
}
static int address(Node *n) {
  if (n->op == ID)
    return emit(ADDRESS, n->id, 0, 0, n->type);
  if (n->op != FIELD && n->op != INDEX)
    return emit(MATERIALIZE, value(n), 0, 0, n->type);
  if (n->op == INDEX && layouts[n->a->type].kind == SLICE) {
    int slice = value(n->a);
    return emit(VIEW_PTR, slice, value(n->b), 0, n->type);
  }
  int base = address(n->a);
  if (n->op == INDEX)
    return emit(INDEX_PTR, base, value(n->b), 0, n->type);
  return emit(FIELD_PTR, base, n->id, 0, n->type);
}
// Keep the lexical owner stack independent of which path is being emitted.
// A consumed slot is zeroed on that path, so cleanup after a join is safe.
static Node *owners[LIMIT];
static int owned, task_mark;
typedef struct {
  int header, exit, base, mark;
} LoopTarget;
static LoopTarget loop;
static void cleanup(int base) {
  for (int j = owned - 1; j >= base; j--)
    if (owners[j])
      emit(RELEASE, owners[j]->id, 0, 0, owners[j]->type);
}
static void return_value(int v) {
  cleanup(0);
  if (task_mark)
    emit(TEXT_RESET, task_mark, 0, 0, 0);
  emit(GIVE, v, 0, 0, 0);
}
static bool lower_block(Node *n);
static bool lower_match(Node *n) {
  int obj = value(n->a), tag = emit(FIELD, obj, 0, 0, I64), join = ++labels;
  bool falls = false;
  for (Node *arm = n->b; arm; arm = arm->next) {
    int next = ++labels;
    // Exhaustiveness makes the last arm unconditional.
    if (arm->next) {
      int yes = ++labels, c = emit(NUM, 0, 0, 0, I64);
      ir[c].num = arm->id;
      int test = emit(EQ, tag, c, 0, LP_BOOL);
      emit(BR, test, yes, next, 0);
      emit(LABEL, yes, 0, 0, 0);
    }
    if (arm->a) {
      Node *p = arm->a;
      int payload = emit(UNPACK_CASE, obj, arm->id, 0, p->type);
      emit(ALLOC, p->id, 0, 0, p->type);
      emit(SET, p->id, payload, 0, p->type);
    }
    if (!lower_block(arm->b)) {
      emit(JUMP, join, 0, 0, 0);
      falls = true;
    }
    if (arm->next)
      emit(LABEL, next, 0, 0, 0);
  }
  if (falls)
    emit(LABEL, join, 0, 0, 0);
  return !falls;
}
static bool lower_body(Node *n) {
  for (; n; n = n->next) {
    int op = n->op;
    if (op == LP_BREAK || op == LP_CONTINUE) {
      cleanup(loop.base);
      if (loop.mark)
        emit(TEXT_RESET, loop.mark, 0, 0, 0);
      emit(JUMP, op == LP_BREAK ? loop.exit : loop.header, 0, 0, 0);
      return true;
    }
    if (op == DISCARD) {
      value(n->a);
      continue;
    }
    if (op == LP_CONST)
      continue;
    if (op == LP_MATCH) {
      if (lower_match(n))
        return true;
      continue;
    }
    if (op == UNSAFE) {
      if (lower_block(n->b))
        return true;
      continue;
    }
    if (op == CYCLE || op == WHEN) {
      int test = ++labels, yes = ++labels, no = ++labels, end = ++labels;
      if (op == CYCLE) {
        emit(JUMP, test, 0, 0, 0);
        emit(LABEL, test, 0, 0, 0);
      }
      int mark =
          dynamic_text && !escaping_text ? emit(TEXT_MARK, 0, 0, 0, 0) : 0;
      int cond = value(n->a);
      if (mark)
        emit(TEXT_RESET, mark, 0, 0, 0);
      emit(BR, cond, yes, no, 0);
      emit(LABEL, yes, 0, 0, 0);
      LoopTarget parent = loop;
      if (op == CYCLE)
        loop = (LoopTarget){test, no, owned, 0};
      bool l = lower_block(n->b);
      loop = parent;
      if (!l)
        emit(JUMP, op == CYCLE ? test : end, 0, 0, 0);
      emit(LABEL, no, 0, 0, 0);
      if (op == WHEN) {
        bool r = lower_block(n->c);
        if (l && r)
          return true;
        if (!r)
          emit(JUMP, end, 0, 0, 0);
        emit(LABEL, end, 0, 0, 0);
      }
      continue;
    }

    if (op == LP_FREE) {
      emit(RELEASE, n->a->id, 0, 0, n->a->type);
      emit(CLEAR_OWNER, n->a->id, 0, 0, n->a->type);
      continue;
    }
    if (op == SET && n->b) {
      int dst = address(n->b);
      int rhs = value(n->a);
      emit(WRITE, dst, rhs, 0, n->a->type);
      continue;
    }
    int v = value(n->a);
    if (op == GIVE || op == SHOW) {
      if (op == GIVE) {
        return_value(v);
        return true;
      }
      emit(op, v, 0, 0, 0);
    } else {
      if (n->a->op == TRANSFER)
        emit(CLEAR_OWNER, n->a->a->id, 0, 0, n->a->type);
      if (resource(n->type) && layouts[n->type].storage != REGION_TYPE)
        owners[owned++] = n;
      if (op == BIND || op == VARY)
        emit(ALLOC, n->id, 0, 0, n->type);
      emit(op == STORE ? STORE : SET, n->id, v, 0, n->a->type);
    }
  }
  return false;
}
// Without a write of text (possibly nested in a record/array), nothing
// allocated here survives fallthrough. Early returns use the task mark.
static bool exports_text(Node *n) {
  for (; n; n = n->next) {
    if (n->op == LP_MATCH)
      for (Node *arm = n->b; arm; arm = arm->next)
        if (exports_text(arm->b))
          return true;
    if (n->op == SET && layouts[n->a->type].has_text)
      return true;
    if ((n->op == CYCLE || n->op == WHEN || n->op == UNSAFE) &&
        (exports_text(n->b) || exports_text(n->c)))
      return true;
  }
  return false;
}
static bool lower_block(Node *n) {
  int base = owned;
  int mark = dynamic_text && !escaping_text && n && !exports_text(n)
                 ? emit(TEXT_MARK, 0, 0, 0, 0)
                 : 0;
  // Use the outermost safe mark inside this iteration. A nested arm
  // cannot reset text assigned into a surviving outer binding.
  int parent_mark = loop.mark;
  if (loop.header && !loop.mark)
    loop.mark = mark;
  bool done = lower_body(n);
  loop.mark = parent_mark;
  if (!done) {
    cleanup(base);
    if (mark)
      emit(TEXT_RESET, mark, 0, 0, 0);
  }
  owned = base;
  return done;
}
void lower(Node *list) {
  length = 1;
  labels = 0;
  loop = (LoopTarget){0};
  for (Node *f = list; f; f = f->next) {
    int task = emit(TASK, f->id, 0, 0, f->type);
    ir[task].abi = f->abi;
    ir[task].symbol = f->t;
    ir[task].narrow = f->narrow;
    for (Node *p = f->a; p; p = p->next) {
      int param = emit(PARAM, p->id, 0, 0, p->type);
      ir[param].narrow = p->narrow;
    }
    if (f->abi == LP_EXTERN) {
      emit(END, 0, 0, 0, 0);
      continue;
    }
    task_mark = dynamic_text && !f->writes_text && !layouts[f->type].has_text
                    ? emit(TEXT_MARK, 0, 0, 0, 0)
                    : 0;
    lower_block(f->b);
    emit(END, 0, 0, 0, 0);
  }
}
