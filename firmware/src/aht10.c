#include "aht10.h"
#include "stm32f4xx_hal.h"
#include "FreeRTOS.h"
#include "task.h"

#define SCL_PIN   GPIO_PIN_0
#define SDA_PIN   GPIO_PIN_1
#define I2C_PORT  GPIOE

#define AHT10_ADDR_W  0x70   /* 0x38 << 1 | 0 */
#define AHT10_ADDR_R  0x71   /* 0x38 << 1 | 1 */

/* error codes returned by aht10_init / aht10_read */
#define AHT10_ERR_NO_ACK_ADDR_W  (-1)
#define AHT10_ERR_NO_ACK_CMD     (-2)
#define AHT10_ERR_NO_ACK_ADDR_R  (-3)
#define AHT10_ERR_BUSY           (-4)

#define HALF_PERIOD_US  5    /* about 100 kHz */

static void delay_us(uint32_t us)
{
    uint32_t ticks = us * (SystemCoreClock / 1000000U);
    uint32_t start = DWT->CYCCNT;
    while ((DWT->CYCCNT - start) < ticks) { }
}

static inline void scl_high(void) { I2C_PORT->BSRR = SCL_PIN; }
static inline void scl_low(void)  { I2C_PORT->BSRR = ((uint32_t)SCL_PIN) << 16; }
static inline void sda_high(void) { I2C_PORT->BSRR = SDA_PIN; }
static inline void sda_low(void)  { I2C_PORT->BSRR = ((uint32_t)SDA_PIN) << 16; }
static inline int  sda_read(void) { return (I2C_PORT->IDR & SDA_PIN) != 0; }

static void i2c_start(void)
{
    sda_high(); scl_high(); delay_us(HALF_PERIOD_US);
    sda_low();  delay_us(HALF_PERIOD_US);
    scl_low();  delay_us(HALF_PERIOD_US);
}

static void i2c_stop(void)
{
    sda_low();  delay_us(HALF_PERIOD_US);
    scl_high(); delay_us(HALF_PERIOD_US);
    sda_high(); delay_us(HALF_PERIOD_US);
}

/* returns 1 if the slave ACKed */
static int i2c_write_byte(uint8_t b)
{
    for (int i = 7; i >= 0; i--) {
        if (b & (1U << i)) { sda_high(); } else { sda_low(); }
        delay_us(HALF_PERIOD_US);
        scl_high(); delay_us(HALF_PERIOD_US);
        scl_low();
    }
    sda_high();                       /* release SDA for the ACK bit */
    delay_us(HALF_PERIOD_US);
    scl_high(); delay_us(HALF_PERIOD_US);
    int ack = !sda_read();            /* ACK = slave pulls SDA low */
    scl_low();
    delay_us(HALF_PERIOD_US);
    return ack;
}

static uint8_t i2c_read_byte(int send_ack)
{
    uint8_t b = 0;
    sda_high();                       /* release SDA */
    for (int i = 0; i < 8; i++) {
        delay_us(HALF_PERIOD_US);
        scl_high(); delay_us(HALF_PERIOD_US);
        b = (uint8_t)((b << 1) | (sda_read() ? 1 : 0));
        scl_low();
    }
    if (send_ack) { sda_low(); } else { sda_high(); }
    delay_us(HALF_PERIOD_US);
    scl_high(); delay_us(HALF_PERIOD_US);
    scl_low();
    sda_high();
    return b;
}

static void i2c_gpio_init(void)
{
    GPIO_InitTypeDef g = {0};
    __HAL_RCC_GPIOE_CLK_ENABLE();
    g.Pin   = SCL_PIN | SDA_PIN;
    g.Mode  = GPIO_MODE_OUTPUT_OD;    /* open-drain: high = released */
    g.Pull  = GPIO_PULLUP;
    g.Speed = GPIO_SPEED_FREQ_MEDIUM;
    HAL_GPIO_Init(I2C_PORT, &g);
    sda_high();
    scl_high();
}

int aht10_init(void)
{
    /* microsecond timer: DWT cycle counter */
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

    i2c_gpio_init();
    vTaskDelay(pdMS_TO_TICKS(50));    /* sensor power-up time */

    /* Initialization / calibration command.
     * AHT10 uses 0xE1; AHT20 (and some clones sold as AHT10) use 0xBE.
     * Try 0xE1 first, then 0xBE. Both are followed by 0x08 0x00. */
    static const uint8_t init_cmds[2] = { 0xE1, 0xBE };
    for (int k = 0; k < 2; k++) {
        i2c_start();
        if (!i2c_write_byte(AHT10_ADDR_W)) {
            i2c_stop();
            return AHT10_ERR_NO_ACK_ADDR_W;   /* sensor not on the bus at all */
        }
        if (i2c_write_byte(init_cmds[k]) && i2c_write_byte(0x08) && i2c_write_byte(0x00)) {
            i2c_stop();
            vTaskDelay(pdMS_TO_TICKS(20));
            return 0;
        }
        i2c_stop();
        vTaskDelay(pdMS_TO_TICKS(5));
    }
    return AHT10_ERR_NO_ACK_CMD;
}

int aht10_read(int32_t *temp_c_x100, int32_t *rh_x100)
{
    uint8_t d[6];

    /* trigger measurement: 0xAC 0x33 0x00 */
    i2c_start();
    if (!i2c_write_byte(AHT10_ADDR_W)) { i2c_stop(); return AHT10_ERR_NO_ACK_ADDR_W; }
    if (!i2c_write_byte(0xAC) || !i2c_write_byte(0x33) || !i2c_write_byte(0x00)) {
        i2c_stop();
        return AHT10_ERR_NO_ACK_CMD;
    }
    i2c_stop();

    vTaskDelay(pdMS_TO_TICKS(90));    /* conversion takes about 75 ms */

    i2c_start();
    if (!i2c_write_byte(AHT10_ADDR_R)) { i2c_stop(); return AHT10_ERR_NO_ACK_ADDR_R; }
    for (int i = 0; i < 6; i++) {
        d[i] = i2c_read_byte(i < 5);
    }
    i2c_stop();

    if (d[0] & 0x80) {
        return AHT10_ERR_BUSY;        /* still measuring */
    }

    uint32_t raw_h = ((uint32_t)d[1] << 12) | ((uint32_t)d[2] << 4) | (d[3] >> 4);
    uint32_t raw_t = ((uint32_t)(d[3] & 0x0F) << 16) | ((uint32_t)d[4] << 8) | d[5];

    *rh_x100     = (int32_t)(((uint64_t)raw_h * 10000U) >> 20);
    *temp_c_x100 = (int32_t)((((uint64_t)raw_t * 20000U) >> 20) - 5000);
    return 0;
}
