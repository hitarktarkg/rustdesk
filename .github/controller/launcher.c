// 通用包的启动程序：按当前架构，用内层对应的 RustDesk 替换自己，参数原样传过去。
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#if defined(__arm64__)
#define ARCH_DIR "arm64"
#elif defined(__x86_64__)
#define ARCH_DIR "x86_64"
#else
#error "不支持的架构"
#endif

int main(int argc, char *argv[]) {
    (void)argc;
    char raw[PATH_MAX], self[PATH_MAX], target[PATH_MAX];
    uint32_t size = sizeof(raw);
    if (_NSGetExecutablePath(raw, &size) != 0 || realpath(raw, self) == NULL) {
        fprintf(stderr, "无法确定程序自身位置\n");
        return 1;
    }
    // self 形如 <包>/Contents/MacOS/<启动程序>，去掉最后两段得到 <包>/Contents
    for (int i = 0; i < 2; i++) {
        char *slash = strrchr(self, '/');
        if (slash == NULL) return 1;
        *slash = '\0';
    }
    int n = snprintf(target, sizeof(target),
                     "%s/Helpers/" ARCH_DIR "/RustDesk-client.app/Contents/MacOS/RustDesk", self);
    if (n < 0 || (size_t)n >= sizeof(target)) {
        fprintf(stderr, "程序所在路径过长\n");
        return 1;
    }
    argv[0] = target;
    execv(target, argv);
    perror(target);
    return 1;
}
