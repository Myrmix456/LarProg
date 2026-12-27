#ifndef LP_UTF8_H
#define LP_UTF8_H
// Returns -1 for malformed UTF-8, including surrogates and overlong forms.
static inline int decode_utf8(const char **at) {
  const unsigned char *p = (const unsigned char *)*at;
  unsigned c = *p++;
  if (c < 128) {
    *at = (const char *)p;
    return (int)c;
  }
  if (c < 194 || c > 244)
    return -1;
  int n = c < 224 ? 1 : c < 240 ? 2 : 3;
  unsigned min = n == 1 ? 128 : n == 2 ? 2048 : 65536;
  c &= 127u >> (n + 1);
  while (n--) {
    if ((*p & 192) != 128)
      return -1;
    c = c * 64 + (*p++ & 63);
  }
  if (c < min || c > 0x10ffff || (c >= 0xd800 && c <= 0xdfff))
    return -1;
  *at = (const char *)p;
  return (int)c;
}
#endif
