#include "lp.h"
static Node pool[LIMIT + 1];
static int count;
void reset_tree(void) { count = 0; }
Node *node(int op, Token t) {
  if (count == LIMIT)
    FAIL(t, 201, "tree limit", "split input");
  Node *n = &pool[count++];
  *n = (Node){.op = op, .t = t};
  return n;
}
