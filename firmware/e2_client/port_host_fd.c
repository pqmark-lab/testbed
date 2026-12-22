/*
 * port_host_fd.c - link_port.h on a host file descriptor (a pty).
 *
 * For e2_client_host_slip: the board's link (link_slip_uart.c) over a pty
 * whose other side the link emulator opens as its "serial port", so the
 * SLIP framing, the emulator's bridge and a profile sit between the client
 * and the DTLS server exactly as on the bench, minus the UART and the FTDI.
 * The fd is set by link_port_host_fd() before link_init().
 */
#define _DEFAULT_SOURCE /* cfmakeraw */

#include "link_port.h"

#include <errno.h>
#include <fcntl.h>
#include <termios.h>
#include <unistd.h>

#include "e2_client.h"

static int fd = -1;
static uint8_t buf[4096];
static size_t have, pos;

void link_port_host_fd(int f);
void link_port_host_fd(int f)
{
    fd = f;
}

int link_port_init(void)
{
    struct termios t;
    if (fd < 0) {
        return -1;
    }
    if (tcgetattr(fd, &t) == 0) { /* raw bytes: no echo, no line discipline */
        cfmakeraw(&t);
        (void)tcsetattr(fd, TCSANOW, &t);
    }
    return fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK) == 0 ? 0 : -1;
}

void link_port_write(const uint8_t *data, size_t len)
{
    while (len > 0) {
        ssize_t n = write(fd, data, len);
        if (n > 0) {
            data += n;
            len -= (size_t)n;
        } else if (n < 0 && errno != EAGAIN && errno != EINTR) {
            return;
        }
    }
}

int link_port_getc(void)
{
    if (pos == have) {
        ssize_t n = read(fd, buf, sizeof buf);
        if (n <= 0) {
            return -1;
        }
        have = (size_t)n;
        pos = 0;
    }
    return buf[pos++];
}

uint32_t link_port_ms(void)
{
    return e2_now_ms();
}

uint32_t link_port_overruns(void)
{
    return 0;
}

void link_port_idle(void)
{
}
