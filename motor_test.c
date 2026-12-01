
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>

#include "pico/stdlib.h"
#include "hardware/adc.h"
#include "hardware/timer.h"

#include "motor_test.h"

// ========================================
// THREE-PHASE SAMPLE STORAGE
// ========================================

static uint16_t samples[TEST_PHASE_COUNT]
                       [TEST_SAMPLE_COUNT];

static uint32_t timestamps[TEST_PHASE_COUNT]
                          [TEST_SAMPLE_COUNT];

static volatile uint32_t sample_index = 0;
static volatile bool capture_active = false;
static volatile bool capture_complete = false;

static uint64_t capture_start_us;

static struct repeating_timer sample_timer;

// ADC channel assignments
static const uint8_t adc_channels[3] = {
    TEST_PHASE_A_CHANNEL,
    TEST_PHASE_B_CHANNEL,
    TEST_PHASE_C_CHANNEL
};

// ========================================
// ADC SAMPLING TIMER
// ========================================

static bool sample_callback(struct repeating_timer *t)
{
    if (sample_index < TEST_SAMPLE_COUNT)
    {
        // Sample all three phases
        for (int phase = 0;
             phase < TEST_PHASE_COUNT;
             phase++)
        {
            adc_select_input(adc_channels[phase]);

            // Discard first conversion after switching
            adc_read();

            // Record individual sampling timestamp
            timestamps[phase][sample_index] =
                (uint32_t)(
                    time_us_64() - capture_start_us
                );

            // Store ADC measurement
            samples[phase][sample_index] =
                adc_read();
        }

        sample_index++;
    }

    if (sample_index >= TEST_SAMPLE_COUNT)
    {
        capture_active = false;
        capture_complete = true;

        return false;
    }

    return true;
}

// ========================================
// INITIALIZE ADC HARDWARE
// ========================================

void motor_test_init(void)
{
    adc_init();

    adc_gpio_init(TEST_PHASE_A_PIN);
    adc_gpio_init(TEST_PHASE_B_PIN);
    adc_gpio_init(TEST_PHASE_C_PIN);

    printf("\n================================\n");
    printf("THREE-PHASE ADC TEST INITIALIZED\n");
    printf("================================\n");

    printf("Phase A: GP28 / ADC2\n");
    printf("Phase B: GP26 / ADC0\n");
    printf("Phase C: GP27 / ADC1\n");

    printf("Sample rate: %d Hz per phase\n",
           1000000 / TEST_SAMPLE_US);

    printf("Samples per phase: %d\n",
           TEST_SAMPLE_COUNT);

    printf("================================\n");
}

// ========================================
// START THREE-PHASE CAPTURE
// ========================================

bool motor_test_start(void)
{
    if (capture_active || capture_complete)
    {
        return false;
    }

    sample_index = 0;
    capture_complete = false;
    capture_active = true;

    capture_start_us = time_us_64();

    bool result = add_repeating_timer_us(
        -TEST_SAMPLE_US,
        sample_callback,
        NULL,
        &sample_timer
    );

    if (!result)
    {
        capture_active = false;

        printf("[TEST] ADC timer failed\n");

        return false;
    }

    return true;
}

// ========================================
// TRANSMIT CAPTURED DATA
// ========================================

void motor_test_update(void)
{
    static bool transmitting = false;
    static uint32_t output_index = 0;

    if (capture_complete && !transmitting)
    {
        transmitting = true;
        output_index = 0;

        printf("WAVEFORM_START\n");

        printf(
            "Time_A_us,ADC_A,Voltage_A,"
            "Time_B_us,ADC_B,Voltage_B,"
            "Time_C_us,ADC_C,Voltage_C\n"
        );
    }

    if (!transmitting)
    {
        return;
    }

    // Send small batches outside the interrupt
    for (int i = 0; i < 2; i++)
    {
        if (output_index >= TEST_SAMPLE_COUNT)
        {
            printf("WAVEFORM_END\n");

            transmitting = false;
            capture_complete = false;

            return;
        }

        float voltage_a =
            samples[0][output_index]
            * (3.3f / 4095.0f);

        float voltage_b =
            samples[1][output_index]
            * (3.3f / 4095.0f);

        float voltage_c =
            samples[2][output_index]
            * (3.3f / 4095.0f);

        printf(
            "%lu,%u,%.4f,"
            "%lu,%u,%.4f,"
            "%lu,%u,%.4f\n",

            (unsigned long)
                timestamps[0][output_index],

            (unsigned int)
                samples[0][output_index],

            voltage_a,

            (unsigned long)
                timestamps[1][output_index],

            (unsigned int)
                samples[1][output_index],

            voltage_b,

            (unsigned long)
                timestamps[2][output_index],

            (unsigned int)
                samples[2][output_index],

            voltage_c
        );

        output_index++;
    }
}
