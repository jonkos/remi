#ifndef LV_CONF_H
#define LV_CONF_H

/* Minimalna LVGL 8.3 konfiguracija za Remija (ostalo su defaulti iz lv_conf_internal.h) */
#define LV_COLOR_DEPTH 16
#define LV_COLOR_16_SWAP 0

#define LV_MEM_CUSTOM 0
#define LV_MEM_SIZE (48U * 1024U)

#define LV_DISP_DEF_REFR_PERIOD 20
#define LV_INDEV_DEF_READ_PERIOD 30

#define LV_USE_LOG 0
#define LV_USE_ASSERT_NULL 0
#define LV_USE_ASSERT_MALLOC 0

#define LV_USE_QRCODE 1

#endif
