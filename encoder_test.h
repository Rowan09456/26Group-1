#ifndef ENCODER_TEST_H
#define ENCODER_TEST_H

#include <stdbool.h>
#include <stdint.h>

// Digital loopback inputs
#define ENCODER_TEST_A_PIN 17
#define ENCODER_TEST_B_PIN 19

// Capture configuration
#define ENCODER_TEST_SAMPLE_US 20
#define ENCODER_TEST_SAMPLES 2000

void encoder_test_init(void);
bool encoder_test_start(void);
void encoder_test_update(void);

#endif