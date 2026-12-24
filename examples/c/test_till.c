#include <stdio.h>
#include "till.h"

static int failed = 0;

static void check(const char *name, int got, int want) {
    printf("%s %s\n", got == want ? "ok" : "FAIL", name);
    failed |= got != want;
}

int main(void) {
    check("few", total(2, 3), 6);
    check("many", total(2, 10), 15);
    return failed;
}
