#ifndef MOTOR_TEST_H
#define MOTOR_TEST_H

#include <stdbool.h>

// Phase A ADC configuration
#define TEST_PHASE_A_PIN       28
#define TEST_PHASE_A_CHANNEL   2

// Phase B ADC configuration
#define TEST_PHASE_B_PIN       26
#define TEST_PHASE_B_CHANNEL   0

// Phase C ADC configuration
#define TEST_PHASE_C_PIN       27
#define TEST_PHASE_C_CHANNEL   1

// Sampling configuration
#define TEST_SAMPLE_US         200
#define TEST_SAMPLE_COUNT      1000
#define TEST_PHASE_COUNT       3

// Function declarations
void motor_test_init(void);
bool motor_test_start(void);
void motor_test_update(void);

#endif