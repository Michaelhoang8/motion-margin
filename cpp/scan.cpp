#include <algorithm>
#include <cmath>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <stdexcept>
#include <string>
#include <thread>
#include <unordered_set>
#include <utility>
#include <vector>

#ifdef _WIN32
#include <io.h>
#else
#include <unistd.h>
#endif

// Wire values are explicitly little-endian. Never reinterpret host-packed structs.
static uint64_t read_uint(std::istream& in, unsigned bytes) {
    uint64_t value = 0;
    for (unsigned i = 0; i < bytes; ++i) {
        const int c = in.get();
        if (c == EOF) throw std::runtime_error("truncated tape");
        value |= uint64_t(uint8_t(c)) << (8 * i);
    }
    return value;
}

static double number(uint64_t bits, unsigned width) {
    if (width == 4) {
        if (bits >> 32) throw std::runtime_error("noncanonical float32 bits");
        uint32_t word = uint32_t(bits);
        float value;
        std::memcpy(&value, &word, 4);
        return double(value);
    }
    double value;
    std::memcpy(&value, &bits, 8);
    return value;
}

static std::string quoted(const std::string& value) {
    std::string result = "\"";
    for (unsigned char c : value) {
        if (c < 32 || c > 126) throw std::runtime_error("non-ASCII tape label");
        if (c == '"' || c == '\\') result += '\\';
        result += char(c);
    }
    return result + '"';
}

struct Ranges {
    uint64_t count = 0, total_ranges = 0;
    uint32_t previous = std::numeric_limits<uint32_t>::max();
    std::vector<std::pair<uint32_t, uint32_t>> shown;
    void add(uint32_t row) {
        ++count;
        if (previous != std::numeric_limits<uint32_t>::max() && previous + 1 == row) {
            if (total_ranges <= 32) shown.back().second = row;
        } else {
            ++total_ranges;
            if (shown.size() < 32) shown.emplace_back(row, row);
        }
        previous = row;
    }
};

static void scan(std::istream& in) {
    char magic[8];
    in.read(magic, 8);
    if (!in || std::memcmp(magic, "MARGIN01", 8)) throw std::runtime_error("bad tape magic");
    const auto channels = read_uint(in, 4);
    if (!channels || channels > 384) throw std::runtime_error("channel bound");
    uint64_t total = 0;
    std::unordered_set<std::string> names;
    std::cout << "{\"schema\":1,\"channels\":[";
    for (uint64_t channel = 0; channel < channels; ++channel) {
        const auto length = read_uint(in, 2);
        if (!length || length > 192) throw std::runtime_error("label bound");
        std::string name(size_t(length), '\0');
        in.read(name.data(), std::streamsize(length));
        const auto width = unsigned(read_uint(in, 1));
        const auto elapsed = read_uint(in, 1);
        const auto rows = read_uint(in, 4);
        if ((width != 4 && width != 8) || elapsed > 1 || !rows || rows > 100000 ||
            (total += rows) > 8000000 || !names.insert(name).second)
            throw std::runtime_error("invalid channel contract");
        std::map<std::string, Ranges> issues;
        for (const auto* key : {"clock_repeat", "clock_regression", "clock_gap", "nonfinite_value",
                                "nonfinite_clock", "ordinal_repeat", "ordinal_regression", "ordinal_gap"})
            issues.emplace(key, Ranges{});
        std::unordered_set<uint64_t> clocks;
        double first_time = 0, last_time = 0, previous_time = 0, previous_value = 0;
        double minimum = std::numeric_limits<double>::infinity();
        double maximum = -minimum;
        uint32_t previous_ordinal = 0;
        uint64_t finite = 0, zeros = 0, equal_values = 0, unchanged = 0, longest = 0;
        for (uint32_t row = 0; row < rows; ++row) {
            const auto ordinal = uint32_t(read_uint(in, 4));
            const auto value_bits = read_uint(in, 8), time_bits = read_uint(in, 8);
            const double value = number(value_bits, width), time = number(time_bits, width);
            if (ordinal > 100000) throw std::runtime_error("source ordinal bound");
            if (std::isfinite(value)) {
                ++finite;
                zeros += value == 0;
                minimum = std::min(minimum, value);
                maximum = std::max(maximum, value);
            } else issues.at("nonfinite_value").add(row);
            if (std::isfinite(time)) clocks.insert(time_bits);
            else issues.at("nonfinite_clock").add(row);
            if (row == 0) first_time = time;
            if (row) {
                if (ordinal == previous_ordinal) issues.at("ordinal_repeat").add(row);
                else if (ordinal < previous_ordinal) issues.at("ordinal_regression").add(row);
                else if (ordinal > previous_ordinal + 1) issues.at("ordinal_gap").add(row);
                if (std::isfinite(time) && std::isfinite(previous_time)) {
                    if (time == previous_time) issues.at("clock_repeat").add(row);
                    else if (time < previous_time) issues.at("clock_regression").add(row);
                    else if (elapsed && time - previous_time > 0.075)
                        issues.at("clock_gap").add(row);
                }
                if (std::isfinite(value) && std::isfinite(previous_value) && value == previous_value) {
                    ++equal_values;
                    ++unchanged;
                } else unchanged = 0;
                longest = std::max(longest, unchanged);
            }
            previous_ordinal = ordinal;
            previous_time = last_time = time;
            previous_value = value;
        }
        auto finite_json = [](double value) {
            if (std::isfinite(value)) std::cout << value;
            else std::cout << "null";
        };
        if (channel) std::cout << ',';
        std::cout << "{\"name\":" << quoted(name) << ",\"rows\":" << rows
                  << ",\"width\":" << width << ",\"elapsed_clock\":" << (elapsed ? "true" : "false")
                  << ",\"finite_values\":" << finite << ",\"zero_values\":" << zeros
                  << ",\"equal_value_edges\":" << equal_values << ",\"longest_equal_edges\":" << longest
                  << ",\"distinct_finite_clock_bits\":" << clocks.size() << ",\"minimum\":";
        finite_json(minimum);
        std::cout << ",\"maximum\":"; finite_json(maximum);
        std::cout << ",\"first_clock\":"; finite_json(first_time);
        std::cout << ",\"last_clock\":"; finite_json(last_time);
        std::cout << ",\"issues\":{";
        bool comma = false;
        for (const auto& [key, ranges] : issues) {
            if (comma) std::cout << ',';
            comma = true;
            std::cout << quoted(key) << ":{\"count\":" << ranges.count
                      << ",\"total_ranges\":" << ranges.total_ranges << ",\"ranges\":[";
            for (size_t j = 0; j < ranges.shown.size(); ++j) {
                if (j) std::cout << ',';
                std::cout << '[' << ranges.shown[j].first << ',' << ranges.shown[j].second << ']';
            }
            std::cout << "]}";
        }
        std::cout << "}}";
    }
    if (in.peek() != EOF) throw std::runtime_error("trailing tape bytes");
    std::cout << "],\"total_rows\":" << total << "}\n";
}

int main(int argc, char** argv) {
    try {
        if (argc != 2 && argc != 3) throw std::runtime_error("usage: margin-scan tape.bin [--owned]");
        if (argc == 3) {
            if (std::string(argv[2]) != "--owned") throw std::runtime_error("unknown option");
            std::thread([] {
                // A blocked iostream/stdio read can retain a stream lock during
                // process teardown. Read only the private descriptor so normal
                // completion never depends on the owner closing its pipe first.
                char byte;
                for (;;) {
#ifdef _WIN32
                    const auto received = _read(0, &byte, 1);
#else
                    const auto received = ::read(STDIN_FILENO, &byte, 1);
#endif
                    if (received > 0 || (received < 0 && errno == EINTR)) continue;
                    break;
                }
                std::_Exit(71); // Private owner pipe closes on parent death.
            }).detach();
        }
        std::ifstream in(argv[1], std::ios::binary);
        if (!in) throw std::runtime_error("cannot open tape");
        std::cout << std::setprecision(17);
        scan(in);
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
