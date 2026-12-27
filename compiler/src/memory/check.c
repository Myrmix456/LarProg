#include "lp.h"
bool resource(int type) {
  return layouts[type].storage != 0;
}
// Only direct projections share the coordinate system of the source slot.
// For a missing upper bound, any valid i64 length fits in this overestimate.
typedef struct {
  uint64_t lo, hi;
} Range;
static bool range_of(const Node *n, Range *r) {
  if (!n || (n->op != VIEW && n->op != INDEX) || n->a->op != ID)
    return false;
  if ((n->b && (n->b->op != NUM || n->b->value < 0)) ||
      (n->c && (n->c->op != NUM || n->c->value < 0)))
    return false;
  r->lo = n->b ? (uint64_t)n->b->value : 0;
  r->hi = n->op == INDEX ? r->lo + 1
          : n->c         ? (uint64_t)n->c->value
                         : INT64_MAX;
  return r->lo <= r->hi;
}
bool disjoint(const Node *left, const Node *right) {
  Range a, b;
  return range_of(left, &a) && range_of(right, &b) &&
         (a.hi <= b.lo || b.hi <= a.lo || a.lo == a.hi || b.lo == b.hi);
}
void exclusive(Node *v, Node **locals, int count, const Node *access) {
  for (int j = 0; j < count; j++) {
    if (layouts[locals[j]->type].storage == LEASE_TYPE &&
        locals[j]->origin == v->id && locals[j]->life != CONSUMED)
      FAIL(v->t, 417, "allocator still owns live blocks",
           "release blocks first");
    Node *init = locals[j]->a;
    if (init && ((init->op == VIEW && init->id == v->id &&
                  !disjoint(init, access)) ||
                 (init->op == CARVE && init->a->id == v->id)))
      FAIL(v->t, 407, "storage is borrowed",
           "end the borrow scope before mutation or release");
  }
}
void consume(Node *v, Node **locals, int count) {
  if (!resource(v->type) || layouts[v->type].storage == REGION_TYPE)
    FAIL(v->t, 410, "not a heap owner",
         "consume a heap, arena, pool or allocated block");
  exclusive(v, locals, count, NULL);
  v->life = CONSUMED;
}
void binding(Node *n) {
  if (layouts[n->type].mutable_view && n->a && n->a->op != VIEW)
    FAIL(n->t, 418, "exclusive slice cannot be copied",
         "use edit(source) to reborrow");
  if (resource(n->type)) {
    if (!n->a || n->a->op == ID)
      FAIL(n->t, 412, "implicit resource copy",
           "use move(owner) or borrow(owner)");
    return;
  }
  if ((n->type == PTR || layouts[n->type].kind == SLICE) && n->op == VARY)
    FAIL(n->t, 401, "address may outlive local storage",
         "use bind for pointers");
}
void access_ptr(Node *n, int unsafe_depth) {
  if (!unsafe_depth)
    FAIL(n->t, 402, "raw pointer access", "use an unsafe block");
}
void writable(Node *n, Node *var) {
  if (var->op != VARY && !layouts[var->type].mutable_view)
    FAIL(n->t, 403, "immutable binding", "declare with vary");
}
