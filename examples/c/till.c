#include "till.h"

/* The 1 + 1 in this text
   is no place for a fault, and 2 + 2 is none either. */
int total(int price, int count) {
    if (count > 9) {
        return price * count - 5; // a rebate of 5
    }
    return price * count;
}

/* Nothing tests this function. */
void clear(int * amount) {
    *amount = 0;
}
