#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(void) {
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    struct timeval timeout = {8,0};
    struct sockaddr_in sa = {.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    socklen_t size = sizeof(sa);
    if (fd < 0 || setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) ||
        bind(fd, (struct sockaddr*)&sa, size) || getsockname(fd,(struct sockaddr*)&sa,&size)) return 1;
    printf("%d\n",ntohs(sa.sin_port));
    fflush(stdout);
    char data[512];
    int n = recvfrom(fd, data, sizeof(data), 0, (struct sockaddr*)&sa, &size);
    if (n < 1) return 2;
    if (sendto(fd, data, n, 0, (struct sockaddr*)&sa, size) != n) return 3;
    if (fwrite(data,1,n,stdout) != (size_t)n) return 4;
    close(fd);
}
