#include "lp.h"
void expect(Node *n, int type) {
  if (n->type != type)
    FAIL(n->t, 301, "type mismatch",
         type == LP_BOOL   ? "expected bool"
         : type == I64     ? "expected i64"
         : type == LP_TEXT ? "expected text"
         : type == PTR     ? "expected *i64"
         : layouts[type].mutable_view
             ? "expected an exclusive slice from edit(source)"
         : layouts[type].kind == SLICE
             ? "check element type and borrow mode"
             : "check the declared type and type arguments");
}
void binary(Node *n) {
  int k = n->op;
  if (n->a->type == LP_TEXT && (k == '+' || k == EQ || k == NE)) {
    expect(n->b, LP_TEXT);
    n->type = k == '+' ? LP_TEXT : LP_BOOL;
    n->op = k == '+' ? CONCAT : k == EQ ? TEXT_EQ : TEXT_NE;
    return;
  }
  if ((k == EQ || k == NE) && n->a->type == LP_BOOL)
    expect(n->b, LP_BOOL);
  else {
    expect(n->a, I64);
    expect(n->b, I64);
  }
  n->type = (k == '<' || k == '>' || (k >= EQ && k <= GE)) ? LP_BOOL : I64;
}
