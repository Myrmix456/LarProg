#include "lp.h"
static const char *ty(int type) {
  if (type == LP_VOID)
    return "void";
  int storage = layouts[type].storage;
  if (storage == LEASE_TYPE)
    return "{ ptr, i64, ptr }";
  if (storage == ARENA_TYPE || storage == POOL_TYPE)
    return "ptr";
  if (storage == BUF_TYPE || storage == REGION_TYPE)
    return "{ ptr, i64 }";
  return type >= FIRST_TYPE                 ? layouts[type].code
         : (type == LP_TEXT || type == PTR) ? "ptr"
                                            : "i64";
}
#define OUT(...) fprintf(out, __VA_ARGS__)
// Convert the C edge to the compiler's internal convention. c_int crosses
// the ABI as i32 and is sign-extended to an LP i64 on entry.
static const char *abi_type(Inst s, bool c) {
  return c && s.narrow ? "i32" : ty(s.type);
}
static void signature(FILE *out, int i, bool c, bool definition) {
  Inst f = ir[i];
  OUT("%s ", abi_type(f, c));
  if (c)
    OUT("@%.*s(", f.symbol.len, source + f.symbol.pos);
  else
    OUT("@.f%d(", f.x);
  for (int j = i + 1; ir[j].op == PARAM; j++) {
    OUT("%s%s", j == i + 1 ? "" : ", ", abi_type(ir[j], c));
    if (definition)
      OUT(" %%p%d", j);
  }
  OUT(")");
}
static void bridge(FILE *out, int i) {
  Inst f = ir[i];
  bool importing = f.abi == LP_EXTERN;
  if (importing) {
    OUT("declare ");
    signature(out, i, true, false);
    OUT("\n");
  }
  OUT("%s", importing ? "define internal " : "define ");
  signature(out, i, !importing, true);
  OUT(" {\n");
  for (int j = i + 1; ir[j].op == PARAM; j++)
    if (ir[j].narrow) {
      if (importing)
        OUT(" %%a%d = trunc i64 %%p%d to i32\n", j, j);
      else
        OUT(" %%a%d = sext i32 %%p%d to i64\n", j, j);
    }
  if (f.type != LP_VOID)
    OUT(" %%r = ");
  OUT("call %s ", abi_type(f, importing));
  if (importing)
    OUT("@%.*s(", f.symbol.len, source + f.symbol.pos);
  else
    OUT("@.f%d(", f.x);
  for (int j = i + 1; ir[j].op == PARAM; j++)
    OUT("%s%s %%%c%d", j == i + 1 ? "" : ", ", abi_type(ir[j], importing),
        ir[j].narrow ? 'a' : 'p', j);
  OUT(")\n");
  if (f.type == LP_VOID)
    OUT(" ret void\n");
  else if (f.narrow) {
    if (importing)
      OUT(" %%v = sext i32 %%r to i64\n ret i64 %%v\n");
    else
      OUT(" %%v = trunc i64 %%r to i32\n ret i32 %%v\n");
  } else
    OUT(" ret %s %%r\n", ty(f.type));
  OUT("}\n");
}
static void initial_arg(FILE *out, int initial) {
  if (initial)
    OUT("ptr %%v%d)\n", initial);
  else
    OUT("ptr null)\n");
}
static int element_width(int type) {
  int elem = layouts[type].elem;
  return elem < FIRST_TYPE ? 8 : layouts[elem].size;
}
void llvm(FILE *out, int entry, bool freestanding) {
  for (int j = FIRST_TYPE; j < last_type; j++) {
    Layout *l = &layouts[j];
    if (l->storage)
      continue;
    OUT("%s = type { ", ty(j));
    if (l->kind == SLICE)
      OUT("ptr, i64");
    if (l->kind == ARRAY)
      OUT("[%d x %s]", l->count, ty(l->elem));
    if (l->kind == CHOICE)
      OUT("i64, [%d x i64]", l->size / 8 - 1);
    else
      for (Node *p = l->fields; p; p = p->next)
        OUT("%s%s", p->id ? ", " : "", ty(p->type));
    OUT(" }\n");
  }
  OUT("declare ptr @lp_pool_typed(i64,i64)\ndeclare ptr @lp_map(ptr)\ndeclare i64 "
      "@lp_capacity(ptr)\n"
      "declare ptr @lp_claim_typed(ptr,i64,i64,ptr)\ndeclare void "
      "@lp_return(ptr,ptr,i64)\n");
  OUT("declare ptr @lp_buffer(i64,i64,ptr)\n");
  OUT("declare ptr @lp_arena_typed(i64,i64)\ndeclare ptr "
      "@lp_alloc_typed(ptr,i64,ptr)\ndeclare void @lp_free(ptr)\n");
  OUT("declare ptr @lp_mark()\ndeclare void @lp_reset(ptr)\n");
  OUT("declare ptr @lp_input()\ndeclare i64 @lp_chars(ptr)\ndeclare i64 "
      "@lp_bytes(ptr)\n"
      "declare ptr @lp_concat(ptr,ptr)\ndeclare i64 @lp_equal(ptr,ptr)\n"
      "declare i64 @lp_code(ptr,i64)\ndeclare ptr @lp_sub(ptr,i64,i64)\n");
  OUT("declare void @lp_range(i64, i64, i64)\n");
  OUT("declare void @lp_bounds(i64, i64)\n");
  OUT("declare i64 @lp_read()\ndeclare void @lp_show(i64)\ndeclare void "
      "@lp_line(ptr)\ndeclare void @lp_fault() noreturn\n");
  for (int i = 1; i < length; i++)
    if (ir[i].op == STR) {
      OUT("@s%d = private constant [%d x i8] c\"", i, ir[i].y + 1);
      for (int j = 0; j < ir[i].y; j++)
        OUT("\\%02X", (unsigned)(unsigned char)strings[ir[i].x + j]);
      OUT("\\00\"\n");
    }
  if (entry >= 0) {
    bool args = false;
    for (int i = 1; i < length; i++)
      if (ir[i].abi == LP_EXTERN && ir[i].symbol.len == 6 &&
          !memcmp(source + ir[i].symbol.pos, "lp_arg", 6))
        args = true;
    if (args)
      OUT("declare void @lp_set_process_args(i32, ptr)\n");
    if (freestanding)
      OUT("define i32 @lp_start() {\n");
    else
      OUT("define i32 @main(i32 %%argc, ptr %%argv) {\n");
    if (args)
      OUT(" call void @lp_set_process_args(i32 %%argc, ptr %%argv)\n");
    OUT(" %%v = call i64 @.f%d()\n %%r = trunc i64 %%v "
        "to "
        "i32\n ret i32 %%r\n}\n",
        entry);
  }
  for (int i = 1; i < length; i++) {
    Inst s = ir[i];
    int k = s.op, x = s.x, y = s.y;
    const char *t = ty(s.type);
    switch (k) {
    case TASK:
      if (s.abi)
        bridge(out, i);
      if (s.abi == LP_EXTERN) {
        while (ir[i].op != END)
          i++;
        break;
      }
      OUT("define internal %s @.f%d(", t, x);
      for (int j = i + 1; ir[j].op == PARAM; j++)
        OUT("%s%s %%p%d", j == i + 1 ? "" : ", ", ty(ir[j].type), ir[j].x);
      OUT(") {\n");
      for (int j = i + 1; ir[j].op != END; j++)
        if (ir[j].op == PARAM || ir[j].op == ALLOC)
          OUT(" %%a%d = alloca %s\n", ir[j].x, ty(ir[j].type));
        else if (ir[j].op == PACK_CASE || ir[j].op == UNPACK_CASE)
          OUT(" %%union%d = alloca %s\n", j,
              ty(ir[j].op == PACK_CASE ? ir[j].type : ir[ir[j].x].type));
        else if (ir[j].op == MATERIALIZE)
          OUT(" %%v%d = alloca %s\n", j, ty(ir[j].type));
      break;
    case PARAM:
      OUT(" store %s %%p%d, ptr %%a%d\n", t, x, x);
      break;
    case ALLOC:
      break;
    case END:
      OUT("}\n");
      break;
    case LABEL:
      OUT("b%d:\n", x);
      break;
    case BR:
      OUT(" %%c%d = trunc i64 %%v%d to i1\n br i1 %%c%d, label %%b%d, label "
          "%%b%d\n",
          i, x, i, y, s.z);
      break;
    case JUMP:
      OUT(" br label %%b%d\n", x);
      break;
    case UNPACK_CASE:
      OUT(" store %s %%v%d, ptr %%union%d\n", ty(ir[x].type), x, i);
      OUT(" %%payload%d = getelementptr %s, ptr %%union%d, i64 0, i32 1\n", i,
          ty(ir[x].type), i);
      OUT(" %%v%d = load %s, ptr %%payload%d\n", i, t, i);
      break;
    case PACK_CASE:
      OUT(" store %s zeroinitializer, ptr %%union%d\n", t, i);
      OUT(" store i64 %d, ptr %%union%d\n", y, i);
      if (x) {
        OUT(" %%payload%d = getelementptr %s, ptr %%union%d, i64 0, i32 1\n", i,
            t, i);
        OUT(" store %s %%v%d, ptr %%payload%d\n", ty(ir[x].type), x, i);
      }
      OUT(" %%v%d = load %s, ptr %%union%d\n", i, t, i);
      break;
    case PART:
      OUT(" %%v%d = insertvalue %s ", i, t);
      if (x)
        OUT("%%v%d", x);
      else
        OUT("poison");
      OUT(", %s %%v%d, %s%d\n", ty(ir[y].type), y,
          layouts[s.type].kind == ARRAY ? "0, " : "", s.z);
      break;
    case MATERIALIZE:
      OUT(" store %s %%v%d, ptr %%v%d\n", t, x, i);
      break;
    case READ_AT:
      OUT(" %%v%d = load %s, ptr %%v%d\n", i, t, x);
      break;
    case TEXT_MARK:
      OUT(" %%v%d = call ptr @lp_mark()\n", i);
      break;
    case TEXT_RESET:
      OUT(" call void @lp_reset(ptr %%v%d)\n", x);
      break;
    case NEW_ARENA:
    case NEW_POOL:
      OUT(" %%v%d = call ptr @%s(i64 %%v%d,i64 %d)\n", i,
          k == NEW_POOL ? "lp_pool_typed" : "lp_arena_typed", x, element_width(s.type));
      break;
    case CLAIM: {
      const char *map = ty((int)s.num);
      OUT(" %%bits%d = call ptr @lp_map(ptr %%v%d)\n", i, x);
      OUT(" %%cap%d = call i64 @lp_capacity(ptr %%v%d)\n", i, x);
      OUT(" %%m%d = insertvalue %s poison, ptr %%bits%d, 0\n", i, map, i);
      OUT(" %%used%d = insertvalue %s %%m%d, i64 %%cap%d, 1\n", i, map, i, i);
      OUT(" %%pos%d = call i64 @.f%d(%s %%used%d, i64 %%v%d)\n", i, s.z, map, i,
          y);
      OUT(" %%buf%d = call ptr @lp_claim_typed(ptr %%v%d,i64 %%pos%d,i64 %%v%d,", i,
          x, i, y);
      initial_arg(out, s.initial);
      OUT(" %%part%d = insertvalue %s poison, ptr %%buf%d, 0\n", i, t, i);
      OUT(" %%pair%d = insertvalue %s %%part%d, i64 %%v%d, 1\n", i, t, i, y);
      OUT(" %%v%d = insertvalue %s %%pair%d, ptr %%v%d, 2\n", i, t, i, x);
      break;
    }
    case NEW_BUF:
    case CARVE:
      if (k == NEW_BUF) {
        OUT(" %%buf%d = call ptr @lp_buffer(i64 %%v%d,i64 %d,", i, x,
            element_width(s.type));
        initial_arg(out, y);
      } else {
        OUT(" %%buf%d = call ptr @lp_alloc_typed(ptr %%v%d,i64 %%v%d,", i, x, y);
        initial_arg(out, s.initial);
      }
      OUT(" %%pair%d = insertvalue %s poison, ptr %%buf%d, 0\n", i, t, i);
      OUT(" %%v%d = insertvalue %s %%pair%d, i64 %%v%d, 1\n", i, t, i,
          k == NEW_BUF ? x : y);
      break;
    case CLEAR_OWNER:
      OUT(" store %s zeroinitializer, ptr %%a%d\n", t, x);
      break;
    case RELEASE:
      OUT(" %%drop%d = load %s, ptr %%a%d\n", i, t, x);
      if (layouts[s.type].storage == LEASE_TYPE) {
        OUT(" %%raw%d = extractvalue %s %%drop%d, 0\n", i, t, i);
        OUT(" %%count%d = extractvalue %s %%drop%d, 1\n", i, t, i);
        OUT(" %%pool%d = extractvalue %s %%drop%d, 2\n", i, t, i);
        OUT(" call void @lp_return(ptr %%pool%d, ptr %%raw%d, i64 %%count%d)\n",
            i, i, i);
      } else if (layouts[s.type].storage == BUF_TYPE) {
        OUT(" %%raw%d = extractvalue %s %%drop%d, 0\n", i, t, i);
        OUT(" call void @lp_free(ptr %%raw%d)\n", i);
      } else
        OUT(" call void @lp_free(ptr %%drop%d)\n", i);
      break;
    case MEASURE:
      OUT(" %%v%d = extractvalue %s %%v%d, 1\n", i, ty(ir[x].type), x);
      break;
    case VIEW_PTR:
      OUT(" %%data%d = extractvalue %s %%v%d, 0\n", i, ty(ir[x].type), x);
      OUT(" %%len%d = extractvalue %s %%v%d, 1\n", i, ty(ir[x].type), x);
      OUT(" call void @lp_bounds(i64 %%v%d, i64 %%len%d)\n", y, i);
      OUT(" %%v%d = getelementptr %s, ptr %%data%d, i64 %%v%d\n", i, t, i, y);
      break;
    case VIEW: {
      Layout *base = &layouts[ir[x].type];
      if (base->kind == ARRAY) {
        OUT(" %%data%d = getelementptr %s, ptr %%v%d, i64 0, i32 0, i64 0\n", i,
            ty(ir[x].type), x);
        OUT(" %%len%d = add i64 0, %d\n", i, base->count);
      } else {
        OUT(" %%data%d = extractvalue %s %%v%d, 0\n", i, ty(ir[x].type), x);
        OUT(" %%len%d = extractvalue %s %%v%d, 1\n", i, ty(ir[x].type), x);
      }
      if (s.z)
        OUT(" %%hi%d = add i64 0, %%v%d\n", i, s.z);
      else
        OUT(" %%hi%d = add i64 0, %%len%d\n", i, i);
      OUT(" call void @lp_range(i64 %%v%d, i64 %%hi%d, i64 %%len%d)\n", y, i,
          i);
      OUT(" %%start%d = getelementptr %s, ptr %%data%d, i64 %%v%d\n", i,
          ty(base->elem), i, y);
      OUT(" %%size%d = sub i64 %%hi%d, %%v%d\n", i, i, y);
      OUT(" %%head%d = insertvalue %s poison, ptr %%start%d, 0\n", i, t, i);
      OUT(" %%v%d = insertvalue %s %%head%d, i64 %%size%d, 1\n", i, t, i, i);
      break;
    }
    case INDEX_PTR:
      OUT(" call void @lp_bounds(i64 %%v%d, i64 %d)\n", y,
          layouts[ir[x].type].count);
      OUT(" %%v%d = getelementptr %s, ptr %%v%d, i64 0, i32 0, i64 %%v%d\n", i,
          ty(ir[x].type), x, y);
      break;
    case FIELD:
      OUT(" %%v%d = extractvalue %s %%v%d, %d\n", i, ty(ir[x].type), x, y);
      break;
    case ADDRESS:
      OUT(" %%v%d = getelementptr %s, ptr %%a%d, i64 0\n", i, t, x);
      break;
    case FIELD_PTR:
      OUT(" %%v%d = getelementptr %s, ptr %%v%d, i64 0, i32 %d\n", i,
          ty(ir[x].type), x, y);
      break;
    case WRITE:
      OUT(" store %s %%v%d, ptr %%v%d\n", t, y, x);
      break;
    case NUM:
      OUT(" %%v%d = add i64 0, %" PRId64 "\n", i, s.num);
      break;
    case ID:
      OUT(" %%v%d = load %s, ptr %%a%d\n", i, t, x);
      break;
    case '&':
      OUT(" %%v%d = getelementptr i64, ptr %%a%d, i64 0\n", i, x);
      break;
    case DEREF:
      OUT(" %%v%d = load i64, ptr %%v%d\n", i, x);
      break;
    case SET:
      OUT(" store %s %%v%d, ptr %%a%d\n", t, y, x);
      break;
    case STORE:
      OUT(" %%d%d = load ptr, ptr %%a%d\n store i64 %%v%d, ptr %%d%d\n", i, x,
          y, i);
      break;
    case GIVE:
      OUT(" ret %s %%v%d\n", ty(ir[x].type), x);
      break;
    case SHOW:
      if (ir[x].type == LP_TEXT) {
        OUT(" call void @lp_line(ptr %%v%d)\n", x);
        break;
      }
      OUT(" call void @lp_show(i64 %%v%d)\n", x);
      break;
    case STR:
      OUT(" %%v%d = getelementptr i8, ptr @s%d, i64 0\n", i, i);
      break;
    case LP_INPUT:
      OUT(" %%v%d = call ptr @lp_input()\n", i);
      break;
    case CHARS:
    case BYTES:
      OUT(" %%v%d = call i64 @lp_%s(ptr %%v%d)\n", i,
          k == CHARS ? "chars" : "bytes", x);
      break;
    case CONCAT:
      OUT(" %%v%d = call ptr @lp_concat(ptr %%v%d, ptr %%v%d)\n", i, x, y);
      break;
    case TEXT_EQ:
    case TEXT_NE:
      OUT(" %%eq%d = call i64 @lp_equal(ptr %%v%d, ptr %%v%d)\n", i, x, y);
      OUT(" %%v%d = xor i64 %%eq%d, %d\n", i, i, k == TEXT_NE);
      break;
    case CODE:
      OUT(" %%v%d = call i64 @lp_code(ptr %%v%d, i64 %%v%d)\n", i, x, y);
      break;
    case SUB:
      OUT(" %%v%d = call ptr @lp_sub(ptr %%v%d, i64 %%v%d, i64 %%v%d)\n", i, x,
          y, s.z);
      break;
    case WORKER:
      OUT(" %%v%d = ptrtoint ptr @.f%d to i64\n", i, x);
      break;
    case CALL:
      if (x < 0) {
        OUT(" %%v%d = call i64 @lp_read()\n", i);
        break;
      }
      if (s.type == LP_VOID)
        OUT(" call void @.f%d(", x);
      else
        OUT(" %%v%d = call %s @.f%d(", i, t, x);
      for (int a = y; a; a = ir[a].next)
        OUT("%s%s %%v%d", a == y ? "" : ", ", ty(ir[a].type), a);
      OUT(")\n");
      break;
    case '!':
      OUT(" %%v%d = xor i64 %%v%d, 1\n", i, x);
      break;
    case NEG:
      OUT(" %%v%d = sub i64 0, %%v%d\n", i, x);
      break;
    case '~':
      OUT(" %%v%d = xor i64 %%v%d, -1\n", i, x);
      break;
    case LP_SHL:
    case LP_SHR:
      OUT(" %%count%d = and i64 %%v%d, 63\n", i, y);
      OUT(" %%v%d = %s i64 %%v%d, %%count%d\n", i,
          k == LP_SHL ? "shl" : "ashr", x, i);
      break;
    case LP_BIT_AND:
    case '^':
    case '|':
      OUT(" %%v%d = %s i64 %%v%d, %%v%d\n", i,
          k == LP_BIT_AND ? "and" : k == '^' ? "xor" : "or", x, y);
      break;
    case '/':
    case '%':
      OUT(" %%zero%d = icmp eq i64 %%v%d, 0\n %%min%d = icmp eq i64 %%v%d, "
          "-9223372036854775808\n %%neg%d = icmp eq i64 %%v%d, -1\n",
          i, y, i, x, i, y);
      OUT(" %%ov%d = and i1 %%min%d, %%neg%d\n %%bad%d = or i1 %%zero%d, "
          "%%ov%d\n",
          i, i, i, i, i, i);
      OUT(" br i1 %%bad%d, label %%fault%d, label %%ok%d\nfault%d:\n call void "
          "@lp_fault()\n unreachable\nok%d:\n",
          i, i, i, i, i);
      OUT(" %%v%d = %s i64 %%v%d, %%v%d\n", i, k == '/' ? "sdiv" : "srem", x,
          y);
      break;
    case '+':
    case '-':
    case '*':
      OUT(" %%v%d = %s i64 %%v%d, %%v%d\n", i,
          k == '+'   ? "add"
          : k == '-' ? "sub"
                     : "mul",
          x, y);
      break;
    default:
      OUT(" %%c%d = icmp %s i64 %%v%d, %%v%d\n", i,
          k == EQ    ? "eq"
          : k == NE  ? "ne"
          : k == '<' ? "slt"
          : k == '>' ? "sgt"
          : k == LE  ? "sle"
                     : "sge",
          x, y);
      OUT(" %%v%d = zext i1 %%c%d to i64\n", i, i);
    }
  }
}
