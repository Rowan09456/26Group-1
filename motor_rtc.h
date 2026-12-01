
#ifndef MOTOR_RTC_H
#define MOTOR_RTC_H

#include <stdbool.h>

// Shared I2C0 bus with OLED
#define RTC_SDA_PIN 4
#define RTC_SCL_PIN 5
#define RTC_ADDRESS 0x68

#ifdef __cplusplus
extern "C" {
#endif

bool motor_rtc_init(void);
void motor_rtc_print(void);

#ifdef __cplusplus
}
#endif

#endif
