
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>

#include "pico/stdlib.h"
#include "hardware/gpio.h"
#include "hardware/timer.h"

#include "encoder_test.h"

// ========================================
// ENCODER SAMPLE STORAGE
// ========================================

static uint32_t timestamps[ENCODER_TEST_SAMPLES];

static uint8_t channel_a[ENCODER_TEST_SAMPLES];
static uint8_t channel_b[ENCODER_TEST_SAMPLES];

static volatile uint32_t sample_index = 0;

static volatile bool capture_active = false;
static volatile bool capture_complete = false;

static uint64_t capture_start_us;

static struct repeating_timer encoder_test_timer;

// ========================================
// DIGITAL SAMPLING CALLBACK
// ========================================

static bool encoder_sample_callback(
    struct repeating_timer *timer)
{
    if (sample_index < ENCODER_TEST_SAMPLES)
    {
        // Record sample timestamp
        timestamps[sample_index] =
            (uint32_t)(
                time_us_64() - capture_start_us
            );

        // Read both GPIO inputs together
        uint32_t gpio_snapshot = gpio_get_all();

        channel_a[sample_index] =
            (gpio_snapshot >> ENCODER_TEST_A_PIN) & 1u;

        channel_b[sample_index] =
            (gpio_snapshot >> ENCODER_TEST_B_PIN) & 1u;

        sample_index++;
    }

    if (sample_index >= ENCODER_TEST_SAMPLES)
    {
        capture_active = false;
        capture_complete = true;

        return false;
    }

    return true;
}

// ========================================
// INITIALIZE ENCODER TEST INPUTS
// ========================================

void encoder_test_init(void)
{
    // Channel A input
    gpio_init(ENCODER_TEST_A_PIN);

    gpio_set_dir(
        ENCODER_TEST_A_PIN,
        GPIO_IN
    );

    gpio_pull_down(ENCODER_TEST_A_PIN);

    // Channel B input
    gpio_init(ENCODER_TEST_B_PIN);

    gpio_set_dir(
        ENCODER_TEST_B_PIN,
        GPIO_IN
    );

    gpio_pull_down(ENCODER_TEST_B_PIN);

    printf("\n================================\n");
    printf("ENCODER TEST INITIALIZED\n");
    printf("================================\n");

    printf("Encoder A input: GP17\n");
    printf("Encoder B input: GP19\n");

    printf(
        "Target sample rate: %d Hz\n",
        1000000 / ENCODER_TEST_SAMPLE_US
    );

    printf(
        "Sample count: %d\n",
        ENCODER_TEST_SAMPLES
    );

    printf("================================\n");
}

// ========================================
// START ENCODER CAPTURE
// ========================================

bool encoder_test_start(void)
{
    if (capture_active || capture_complete)
    {
        return false;
    }

    sample_index = 0;

    capture_active = true;
    capture_complete = false;

    capture_start_us = time_us_64();

    bool result = add_repeating_timer_us(
        -ENCODER_TEST_SAMPLE_US,
        encoder_sample_callback,
        NULL,
        &encoder_test_timer
    );

    if (!result)
    {
        capture_active = false;

        printf("[ENCODER TEST] Timer failed\n");

        return false;
    }

    return true;
}

// ========================================
// TRANSMIT CAPTURED ENCODER DATA
// ========================================

void encoder_test_update(void)
{
    static bool transmitting = false;
    static uint32_t output_index = 0;

    if (capture_complete && !transmitting)
    {
        transmitting = true;
        output_index = 0;

        printf("ENCODER_START\n");

        printf("Time_us,Encoder_A,Encoder_B\n");
    }

    if (!transmitting)
    {
        return;
    }

    // Transmit small batches outside interrupt
    for (int i = 0; i < 5; i++)
    {
        if (output_index >= ENCODER_TEST_SAMPLES)
        {
            printf("ENCODER_END\n");

            transmitting = false;
            capture_complete = false;

            return;
        }

        printf(
            "%lu,%u,%u\n",

            (unsigned long)
                timestamps[output_index],

            (unsigned int)
                channel_a[output_index],

            (unsigned int)
                channel_b[output_index]
        );

        output_index++;
    }
}
