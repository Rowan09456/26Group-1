#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>

#include "pico/stdlib.h"

// Motor controller modules
#include "motor_types.h"
#include "motor_control.h"
#include "motor_pwm.h"
#include "motor_oled.h"
#include "gpio_buttons.h"
#include "motor_encoder.h"
#include "motor_http.h"
#include "motor_rtc.h"
#include "motor_test.h"
#include "encoder_test.h"

// ========================================
// SYSTEM TIMING CONFIGURATION
// ========================================

#define UPDATE_MS       100
#define DISPLAY_MS      250
#define PRINT_MS        1000
#define CAPTURE_MS      5000

#define TEST_MODE_NONE      0
#define TEST_MODE_WAVEFORM  1
#define TEST_MODE_ENCODER   2
#define ACTIVE_TEST_MODE TEST_MODE_WAVEFORM

// ========================================
// SYSTEM TIME
// ========================================

static uint32_t current_ms(void)
{
    return to_ms_since_boot(get_absolute_time());
}

// ========================================
// SERIAL STATUS REPORTING
// ========================================

static void print_status(void)
{
    float phase_a;
    float phase_b;
    float phase_c;

    waveform_get_phases(
        &phase_a,
        &phase_b,
        &phase_c
    );

    float encoder_hz =
        (motor.rpm * ENCODER_PPR) / 60.0f;

    printf("\n");
    printf("================================\n");
    printf("    GROUP 1 MOTOR CONTROLLER    \n");
    printf("================================\n");

    printf("STATE: %s\n",
        state_name(motor.state));

    printf("FREQUENCY: %.2f Hz\n",
        motor.frequency_hz);

    printf("RPM: %.1f\n",
        motor.rpm);

    printf("DIRECTION: %s\n",
        motor.reverse_direction
        ? "REVERSE (ACB)"
        : "FORWARD (ABC)");

    printf("SLIP FACTOR: %.2f\n",
        motor.slip_factor);

    printf("\n--- THREE-PHASE PWM ---\n");

    printf("PHASE A: %+.3f\n", phase_a);
    printf("PHASE B: %+.3f\n", phase_b);
    printf("PHASE C: %+.3f\n", phase_c);

    printf("PWM OUTPUTS: %s\n",
        waveform_is_enabled()
        ? "ACTIVE"
        : "OFF");

    printf("PWM PINS: GP14 / GP15 / GP16\n");

    printf("\n--- ROTARY ENCODER ---\n");

    printf("ENCODER PPR: %d\n",
        ENCODER_PPR);

    printf("ENCODER FREQUENCY: %.2f Hz\n",
        encoder_hz);

    printf("ENCODER DIRECTION: %s\n",
        motor.reverse_direction
        ? "CCW"
        : "CW");

    printf("ENCODER COMMAND: %s\n",
        motor.rpm > 0.0f
        ? "ACTIVE"
        : "OFF");

    printf("ENCODER A: GP20\n");
    printf("ENCODER B: GP21\n");

    printf("\n--- NETWORK STATUS ---\n");

    printf("WIFI: %s\n",
        motor_http_is_connected()
        ? "CONNECTED"
        : "DISCONNECTED");

    printf("\n--- DIAGNOSTIC TESTING ---\n");
#if ACTIVE_TEST_MODE == TEST_MODE_ENCODER
    printf("TEST MODE: ENCODER\n");
    printf("ENCODER INPUT A: GP17\n");
    printf("ENCODER INPUT B: GP19\n");
    printf("SAMPLE RATE TARGET: %d Hz\n", 1000000 / ENCODER_TEST_SAMPLE_US);
    printf("SAMPLE COUNT: %d\n", ENCODER_TEST_SAMPLES);
#elif ACTIVE_TEST_MODE == TEST_MODE_WAVEFORM
    printf("TEST MODE: THREE-PHASE WAVEFORM\n");
    printf("ADC INPUTS: GP28 / GP26 / GP27\n");
    printf("SAMPLE RATE PER PHASE: %d Hz\n", 1000000 / TEST_SAMPLE_US);
    printf("SAMPLES PER PHASE: %d\n", TEST_SAMPLE_COUNT);
#else
    printf("TEST MODE: NONE\n");
#endif

    printf("================================\n");
}

// ========================================
// MAIN APPLICATION
// ========================================

int main(void)
{
    // Initialize USB serial communication
    stdio_init_all();

    printf("\n");
    printf("GROUP 1 MOTOR CONTROLLER\n");
    printf("Initializing system...\n");

    // ====================================
    // HARDWARE INITIALIZATION
    // ====================================

    gpio_buttons_init();

    pwm_init_three_phase();

    motor_control_init();

    sync_waveform_with_motor();

    motor_encoder_init();

    motor_encoder_update();

    motor_oled_init();

    // Initialize ADC waveform testing
    motor_test_init();
    encoder_test_init();

    // ====================================
    // WAVEFORM TIMER
    // ====================================

    bool waveform_timer_ok =
        waveform_timer_start();

    if (!waveform_timer_ok)
    {
        printf("ERROR: Waveform timer failed\n");

        waveform_emergency_off();

        motor_encoder_stop();

        while (true)
        {
            sleep_ms(100);
        }
    }

    // ====================================
    // ENCODER TIMER
    // ====================================

    bool encoder_timer_ok =
        motor_encoder_start();

    if (!encoder_timer_ok)
    {
        printf("ERROR: Encoder timer failed\n");

        waveform_emergency_off();

        motor_encoder_stop();

        while (true)
        {
            sleep_ms(100);
        }
    }

    // ====================================
    // INITIAL EMERGENCY STOP CHECK
    // ====================================

    if (estop_is_pressed())
    {
        emergency_stop();

        motor_encoder_stop();
    }

    // ====================================
    // RTC INITIALIZATION
    // ====================================

    motor_rtc_init();

    // ====================================
    // HTTP / WIFI INITIALIZATION
    // ====================================

    motor_http_init();

    // ====================================
    // INITIAL DISPLAY
    // ====================================

    oled_show_motor();

    print_status();

    // ====================================
    // TIMING VARIABLES
    // ====================================

    uint32_t last_update_ms = current_ms();

    uint32_t last_display_ms = last_update_ms;

    uint32_t last_print_ms = last_update_ms;

    uint32_t last_capture_ms = 0;

    // ====================================
    // MAIN CONTROL LOOP
    // ====================================

    while (true)
    {
        uint32_t now_ms = current_ms();

        // ================================
        // EMERGENCY STOP
        // Highest priority operator input
        // ================================

        if (estop_is_pressed() &&
            motor.state != MOTOR_ESTOP)
        {
            emergency_stop();

            motor_encoder_stop();

            printf("[EVENT] EMERGENCY STOP\n");
        }

        // ================================
        // READ OPERATOR BUTTONS
        // ================================

        bool start_event =
            start_button_pressed(now_ms);

        bool stop_event =
            stop_button_pressed(now_ms);

        bool reset_event =
            reset_button_pressed(now_ms);

        // ================================
        // RESET COMMAND
        // ================================

        if (reset_event)
        {
            reset_motor();
        }

        // ================================
        // DIRECTION SELECTION
        // Only permitted while IDLE
        // ================================

        if (motor.state == MOTOR_IDLE)
        {
            bool reverse =
                direction_is_reverse();

            if (reverse != motor.reverse_direction)
            {
                motor.reverse_direction = reverse;

                sync_waveform_with_motor();

                motor_encoder_update();

                printf("DIRECTION CHANGED: %s\n",
                    reverse
                    ? "REVERSE (ACB)"
                    : "FORWARD (ABC)");
            }
        }

        // ================================
        // START AND STOP COMMANDS
        // ================================

        if (motor.state != MOTOR_ESTOP &&
            !estop_is_pressed())
        {
            // STOP takes priority over START
            if (stop_event)
            {
                if (motor.state == MOTOR_IDLE)
                {
                    printf(
                        "[ERROR] STOP pressed while IDLE\n"
                    );
                }
                else
                {
                    normal_stop();
                }
            }
            else if (start_event && !reset_event)
            {
                motor_state_t previous_state =
                    motor.state;

                start_motor();

                if (previous_state == MOTOR_IDLE &&
                    motor.state == MOTOR_STARTUP)
                {
                    last_update_ms = now_ms;

                    printf("[EVENT] MOTOR STARTUP\n");
                }
            }
        }

        // ================================
        // MOTOR FREQUENCY RAMP
        // ================================

        if ((uint32_t)(now_ms - last_update_ms)
            >= UPDATE_MS)
        {
            float dt =
                (uint32_t)(now_ms - last_update_ms)
                / 1000.0f;

            update_motor(dt);

            last_update_ms = now_ms;
        }

        // ================================
        // ROTARY ENCODER UPDATE
        // ================================

        motor_encoder_update();

        // ================================
        // AUTOMATED HARDWARE TESTING
        // Capture every 5 seconds while running
        // ================================

        if (motor.state == MOTOR_RUNNING &&
            (uint32_t)(now_ms - last_capture_ms) >= CAPTURE_MS)
        {
            bool capture_started = false;
#if ACTIVE_TEST_MODE == TEST_MODE_WAVEFORM
            capture_started = motor_test_start();
#elif ACTIVE_TEST_MODE == TEST_MODE_ENCODER
            capture_started = encoder_test_start();
#endif
            if (capture_started)
            {
                last_capture_ms = now_ms;
            }
        }

#if ACTIVE_TEST_MODE == TEST_MODE_WAVEFORM
        motor_test_update();
#elif ACTIVE_TEST_MODE == TEST_MODE_ENCODER
        encoder_test_update();
#endif

        // ================================
        // HTTP REMOTE REPORTING
        // ================================

        motor_http_update(&motor);

        // ================================
        // OLED DISPLAY UPDATE
        // ================================

        if ((uint32_t)(now_ms - last_display_ms)
            >= DISPLAY_MS)
        {
            oled_show_motor();

            last_display_ms = now_ms;
        }

        // ================================
        // SERIAL AND RTC REPORTING
        // ================================

        if ((uint32_t)(now_ms - last_print_ms)
            >= PRINT_MS)
        {
            print_status();

            motor_rtc_print();

            last_print_ms = now_ms;
        }

        // Small main-loop delay
        sleep_ms(5);
    }

    return 0;
}
