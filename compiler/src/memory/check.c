#include "lp.h"
bool resource(int type) {
  return layouts[type].owning || type == POOL_TYPE || type == LEASE_TYPE ||
         type == BUF_TYPE || type == ARENA_TYPE || type == REGION_TYPE;
}
void exclusive(Node *v, Node **locals, int count) {
  for (int j = 0; j < count; j++) {
    if (locals[j]->type == LEASE_TYPE && locals[j]->origin == v->id &&
        locals[j]->life != CONSUMED)
      FAIL(v->t, 417, "allocator still owns live blocks",
           "release blocks first");
    Node *init = locals[j]->a;
    if (init && ((init->op == VIEW && init->id == v->id) ||
                 (init->op == CARVE && init->a->id == v->id)))
      FAIL(v->t, 407, "storage is borrowed",
           "end the borrow scope before mutation or release");
  }
}
void consume(Node *v, Node **locals, int count) {
  if (!resource(v->type) || v->type == REGION_TYPE)
    FAIL(v->t, 410, "not a heap owner",
         "consume a heap, arena, pool or allocated block");
  exclusive(v, locals, count);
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
