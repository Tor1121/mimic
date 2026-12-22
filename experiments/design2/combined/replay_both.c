// Use as REPLAY_SIM for the unchanged recorder. The recorder can keep many
// models live in one test. Start the two simulators only when a model ends.
// Seal its input so both simulators have to read the very same bytes.
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static void fail(const char *message) {
    perror(message);
    exit(2);
}

static int replay(const char *label, const char *path, int input, off_t bytes,
                  const char *expected) {
    if (lseek(input, 0, SEEK_SET) != 0) fail("rewind");
    int output = memfd_create("verdict", MFD_CLOEXEC);
    if (output < 0) fail("verdict");
    pid_t child = fork();
    if (child < 0) fail("fork");
    if (child == 0) {
        if (dup2(input, STDIN_FILENO) < 0 || dup2(output, STDOUT_FILENO) < 0)
            fail("redirect");
        execl(path, path, (char *)NULL);
        fail("start simulator");
    }
    int status;
    if (waitpid(child, &status, 0) != child) fail("wait");
    char report[512];
    ssize_t n = pread(output, report, sizeof report, 0);
    if (n < 0) fail("read verdict");
    close(output);
    if (WIFEXITED(status) && WEXITSTATUS(status) == 0 &&
        lseek(input, 0, SEEK_CUR) == bytes && (size_t)n == strlen(expected) &&
        !memcmp(report, expected, (size_t)n)) return 0;
    printf("%s replay failed (%d) %.*s\n", label, status, (int)n, report);
    return 1;
}

int main(void) {
    const char *control = getenv("FROZEN_SIM"), *trial = getenv("CANDIDATE_SIM");
    struct stat a, b;
    if (!control || !trial || *control != '/' || *trial != '/' ||
        stat(control, &a) || stat(trial, &b) ||
        (a.st_dev == b.st_dev && a.st_ino == b.st_ino)) {
        puts("Set FROZEN_SIM and CANDIDATE_SIM to two distinct absolute paths");
        return 2;
    }
    int input = memfd_create("replay", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (input < 0) fail("replay");
    unsigned char buf[65536];
    size_t n;
    while ((n = fread(buf, 1, sizeof buf, stdin)) != 0) {
        if (write(input, buf, n) != (ssize_t)n) fail("record");
    }
    if (ferror(stdin)) fail("read clocks");
    if (fcntl(input, F_ADD_SEALS, F_SEAL_WRITE | F_SEAL_GROW | F_SEAL_SHRINK))
        fail("seal");
    off_t bytes = lseek(input, 0, SEEK_CUR);
    if (bytes < 0 || bytes % 16) {
        puts("Incomplete clock record");
        return 2;
    }
    char expected[64];
    snprintf(expected, sizeof expected, "%lld clocks identical\n", (long long)bytes / 16);
    int bad = replay("frozen", control, input, bytes, expected);
    bad |= replay("candidate", trial, input, bytes, expected);
    if (!bad) fputs(expected, stdout);
    return bad;
}
