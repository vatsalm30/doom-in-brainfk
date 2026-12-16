/* bf_c_main.c: main() for programs written by bf2macho -C. Calls bf_step() once per tick (one # = one tick).
 * Natively bf_present paces the loop at 60 ticks a second. In the browser the loop is driven by
 * requestAnimationFrame, whose rate is the display's (60, 120, 144 Hz ...), so here the ticks are made
 * independent of it: a clock adds up real time and bf_step runs once per 1/60 s of it, however many
 * (or few) animation frames that takes. A slow machine runs up to MAX_CATCHUP ticks per animation frame. */
#include <stdlib.h>
#ifdef __EMSCRIPTEN__
#include <emscripten.h>
#endif

#define TICK_HZ 60
#define MAX_CATCHUP 4

void bf_init(void);
int bf_step(void);
void bf_finish(void);

#ifdef __EMSCRIPTEN__
static void frame(void) {
    static double last, acc;
    double now = emscripten_get_now(), dt = last ? now - last : 0;
    last = now;
    if (dt > 100) dt = 100;                       /* tab was in the background: do not fast forward */
    acc += dt;
    const double tick = 1000.0 / TICK_HZ;
    for (int n = 0; acc >= tick && n < MAX_CATCHUP; n++, acc -= tick) {
        if (!bf_step()) { emscripten_cancel_main_loop(); return; }
    }
    if (acc > tick) acc = tick;                   /* could not keep up: drop the backlog */
}
#else
static void frame(void) {
    if (!bf_step()) { bf_finish(); exit(0); }
}
#endif

int main(void) {
    bf_init();
#ifdef __EMSCRIPTEN__
    emscripten_set_main_loop(frame, 0, 1);
#else
    for (;;) frame();
#endif
    return 0;
}
