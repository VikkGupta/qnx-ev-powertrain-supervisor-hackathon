#include <stdio.h>
int main(void) {
#ifdef __QNXNTO__
    puts("Hello from native QNX!");
#else
    puts("Hello from POSIX host (not QNX)!");
#endif
    return 0;
}
