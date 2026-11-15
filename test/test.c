#include <stdio.h>
#include "pico/stdlib.h"

int comprobar_acceso(int clave) {
    if (clave == 1337) {
        printf("\n[+] ACCESO CONCEDIDO: ¡Has alterado el silicio!\n");
        return 1;
    }
    printf("\n[-] ACCESO DENEGADO: Clave incorrecta.\n");
    return 0;
}

int main() {
    stdio_init_all();
    sleep_ms(3000); // Tiempo para conectar la consola serie

    volatile int intento = 0; // Condición que siempre fallará
    comprobar_acceso(intento);

    while (true) {
        tight_loop_contents();
    }
}