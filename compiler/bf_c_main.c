/* bf_c_main.c: main() for programs written by bf2macho -C. Calls bf_step() once per frame.
 * Natively it just loops; with Emscripten it hands the loop to the browser (requestAnimationFrame). */
#include <stdlib.h>
#ifdef __EMSCRIPTEN__
#include <emscripten.h>
#endif

void bf_init(void);
int bf_step(void);
void bf_finish(void);

static void frame(void) {
    if (!bf_step()) {
#ifdef __EMSCRIPTEN__
        emscripten_cancel_main_loop();
#else
        bf_finish();
        exit(0);
#endif
    }
}

int main(void) {
    bf_init();
#ifdef __EMSCRIPTEN__
    emscripten_set_main_loop(frame, 0, 1);
#else
    for (;;) frame();
#endif
    return 0;
}
