/* PC test for cry.c: reads raw int16 samples (16000) from a file, prints the int8 input hash/range and the result.
 * usage: host_test samples.raw [dump_input.bin] */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "cry.h"
static uint32_t arena[CRY_ARENA_BYTES / 4];
int main(int argc, char **argv)
{
    FILE *f = fopen(argv[1], "rb");
    size_t n = fread(arena, 2, CRY_WINDOW_SAMPLES, f);
    fclose(f);
    if (n != CRY_WINDOW_SAMPLES) { puts("short file"); return 1; }
    cry_extract(arena);
    if (argc > 2) { FILE *o = fopen(argv[2], "wb"); fwrite(arena, 1, 2020, o); fclose(o); }
    cry_result_t r;
    cry_infer(arena, &r);
    printf("%d %.4f %.4f\n", r.q_logit, r.logit, r.prob);
    return 0;
}
