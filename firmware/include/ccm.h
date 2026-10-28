#ifndef CCM_H
#define CCM_H

#include <stddef.h>
#include <stdint.h>

/* The 64 KB core-coupled RAM (0x10000000) is used by two features that never
 * run at the same time: the TLS memory of the upload, and the 2 s audio
 * recording. Whoever needs it takes it, uses it, gives it back. The CPU can
 * reach this RAM, the DMA cannot, so nothing that is sent through DMA may live
 * in it. */
#define CCM_BASE ((void *)0x10000000UL)
#define CCM_SIZE (64U * 1024U)

/* Returns the start of the RAM, or NULL if it stayed busy for wait_ms. */
void *ccm_take(uint32_t wait_ms);
void ccm_give(void);

#endif
