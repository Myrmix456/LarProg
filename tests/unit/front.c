#include "lp.h"
int main(void) {
  strcpy(source, "task foo // test\n <- 34 != \"ok\"");
  scan("unit", strlen(source));
  int expected[] = {TASK, ID, SET, NUM, NE, STR, END};
  for (int i = 0; i < 7; i++)
    if (tokens[i].k != expected[i])
      return 1;
  strcpy(source, "task main() -> i64 { give 2+3*4; }");
  scan("unit", strlen(source));
  Node *tree = parse();
  if (tree->b->a->op != '+' || tree->b->a->b->op != '*')
    return 2;
  if (analyze(tree) != tree || tree->b->a->type != I64)
    return 3;
  lower(tree);
  fold();
  if (ir[length - 3].op != NUM || ir[length - 3].num != 14)
    return 4;
  strcpy(
      source,
      "record Box[T] { v:T; } task make[T](v:T) -> Box[T] { give Box[T](v); } "
      "task main() -> i64 { bind x=make[bool](true); bind y=make[bool](false); "
      "give 0; }");
  scan("unit", strlen(source));
  tree = parse();
  analyze(tree);
  if (!tree->next || tree->next->next || last_type != FIRST_TYPE + 1)
    return 5;
  if (layouts[FIRST_TYPE].fields->type != LP_BOOL)
    return 6;
  strcpy(source, "choice C { Empty; Big([i64;3]); Small(i64); } "
                 "task main() -> i64 { match C.Small(2) { Empty {give 0;} "
                 "Big(_) {give 1;} Small(x) {give x;} } }");
  modules("unit.larp", strlen(source));
  tree = parse();
  analyze(tree);
  lower(tree);
  if (layouts[FIRST_TYPE].size != 32 || layouts[FIRST_TYPE].count != 3)
    return 7;
  int unpacked = 0;
  for (int i = 1; i < length; i++)
    if (ir[i].op == UNPACK_CASE)
      unpacked++;
  if (unpacked != 1)
    return 8;
  strcpy(source, "task get() -> Result[i64,bool] {bind owner=heap(1); give "
                 "Ok(Result[i64,bool].Err(false)?);}"
                 " task main() -> i64 {give 0;}");
  modules("unit.larp", strlen(source));
  tree = parse();
  analyze(tree);
  lower(tree);
  int releases = 0;
  for (int i = 1; i < length; i++)
    if (ir[i].op == RELEASE)
      releases++;
  if (releases != 2)
    return 9;
  return 0;
}
