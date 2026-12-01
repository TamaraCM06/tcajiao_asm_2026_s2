#ifndef PRUEBA_QUEUE_H
#define PRUEBA_QUEUE_H
#include <stddef.h>
#include <stdint.h>
typedef void *QueueHandle_t;
QueueHandle_t xQueueCreate(unsigned longitud, size_t tamano);
int xQueueReceive(QueueHandle_t cola, void *valor, uint32_t espera);
int xQueueOverwrite(QueueHandle_t cola, const void *valor);
#endif
