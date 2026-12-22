/* link_udp_host.h - peer address for link_udp_host.c (host build only). */
#ifndef LINK_UDP_HOST_H
#define LINK_UDP_HOST_H

/* Set the UDP peer before link_init(). Returns 0, or -1 for a bad address. */
int link_udp_host_config(const char *host, unsigned port);

#endif /* LINK_UDP_HOST_H */
