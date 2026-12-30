"""Host checks: python3 -m unittest discover -s tests -p test_default_log_name.py"""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

# The card is the current directory. Without GPS time, the clock reads 0.
PREFIX = r"""
#include <dirent.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#define LOG_PATH_LENGTH 64
#define DEFAULT_NAME_GPS_WAIT_MS 3000
#define pdMS_TO_TICKS(ms) (ms)
typedef uint32_t TickType_t;
static TickType_t ticks;
static unsigned lookups;
static TickType_t xTaskGetTickCount(void) { return ticks; }
static void vTaskDelay(TickType_t delay) { ticks += delay; }
static int64_t absolute_clock_now_utc(void) { return 0; }
static int card_stat(const char *path, struct stat *info)
{
    lookups++;
    return stat(path + sizeof("/sdcard/") - 1, info);
}
#define opendir(path) opendir(".")
#define stat(path, info) card_stat(path, info)
"""

MAIN = r"""
int main(void)
{
    char path[LOG_PATH_LENGTH];
    choose_default_log_path(path, sizeof(path));
    printf("%s %u\n", path, lookups);
    return 0;
}
"""


class DefaultLogNameTests(unittest.TestCase):
    def name_after(self, *files):
        """Return the name picked without GPS time, and the number of files looked up."""
        source = (ROOT / "src/logger/data_logger.c").read_text()
        cut = source[source.index("static bool delay_has_passed("):
                     source.index("data_logger_start_result_t data_logger_prepare(")]
        with tempfile.TemporaryDirectory() as directory:
            program, binary, card = (Path(directory) / name for name in ("name.c", "name", "card"))
            program.write_text(PREFIX + cut + MAIN)
            subprocess.run(["cc", "-std=c11", "-D_DEFAULT_SOURCE", "-Wall", "-Wextra", "-Werror",
                            str(program), "-o", str(binary)], check=True)
            card.mkdir()
            for name in files:
                (card / name).touch()
            result = subprocess.run([str(binary)], cwd=card, capture_output=True, text=True, check=True)
        path, lookups = result.stdout.split()
        return path, int(lookups)

    def test_empty_card_starts_at_one(self):
        self.assertEqual(self.name_after(), ("/sdcard/log_0001.bin", 2))

    def test_full_card_costs_no_more_lookups(self):
        logs = [f"log_{index:04}.bin{end}" for index in range(1, 805) for end in ("", ".utc")]
        self.assertEqual(self.name_after(*logs), ("/sdcard/log_0805.bin", 2))

    def test_companion_without_its_log_takes_the_name(self):
        self.assertEqual(self.name_after("log_0007.bin.utc"), ("/sdcard/log_0008.bin", 2))

    def test_dated_and_typed_names_do_not_count(self):
        names = ["log_2026-11-08_15-04-00.bin", "log_12_brakes.bin", "Test_BajaApp_1.bin", "log_0003.bin"]
        self.assertEqual(self.name_after(*names), ("/sdcard/log_0004.bin", 2))


if __name__ == "__main__":
    unittest.main()
