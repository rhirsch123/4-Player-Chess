#include "nnue.h"
#include <fstream>
#include <mutex>
#include <stdexcept>

namespace NNUE {
    struct Network {
        alignas(64) int16_t l1_weights[INPUT_SIZE][L1_SIZE];
        alignas(64) int16_t l1_biases[L1_SIZE];
        alignas(64) int16_t output_weights[L1_SIZE];
                    int16_t output_bias;
    } network;


    void init() {
        static std::once_flag once;
        std::call_once(once, []() {
            std::ifstream file(NNUE_PATH, std::ios::binary);
            file.read(reinterpret_cast<char*>(network.l1_weights), sizeof(network.l1_weights));
            file.read(reinterpret_cast<char*>(network.l1_biases), sizeof(network.l1_biases));
            file.read(reinterpret_cast<char*>(network.output_weights), sizeof(network.output_weights));
            file.read(reinterpret_cast<char*>(&network.output_bias), sizeof(network.output_bias));
            if (!file) {
                throw std::runtime_error("Failed to load NNUE: " NNUE_PATH);
            }
        });
    }


    void reset_accumulator(Position& position, Accumulator& accumulator) {
        for (int turn = 0; turn < 4; turn++) {
            int16_t* acc = accumulator.acc[turn];
            std::memcpy(acc, network.l1_biases, L1_SIZE * sizeof(int16_t));

            for (int s = 0; s < 196; s++) {
                int piece = position.piece_on(s);
                if (!piece) continue;

                int idx = make_index(s, piece, turn);
                for (int i = 0; i < L1_SIZE; i++) {
                    acc[i] += network.l1_weights[idx][i];
                }
            }
            accumulator.clean[turn] = true;
        }
    }

    static inline int crelu(int x, int max) {
        return x < 0 ? 0 : (x > max ? max : x);
    }

    static int evaluate_accumulator(const int16_t* acc) {
        int32_t output = network.output_bias;
        for (int i = 0; i < L1_SIZE; i++) {
            output += crelu(acc[i], QA) * network.output_weights[i];
        }
        return std::lround(static_cast<double>(output) * SCALE / (QA * QB));
    }

    // not optimized - used for debugging
    int evaluate(Position& position) {
        Accumulator accumulator;
        reset_accumulator(position, accumulator);
        return evaluate_accumulator(accumulator.acc[position.turn]);
    }


    // update one fixed perspective from its clean parent
    void update_accumulator(Accumulator* accumulator, int turn) {
        const DirtyPieces& dps = accumulator->dps;
        int16_t* acc = accumulator->acc[turn];
        const int16_t* prev_acc = (accumulator - 1)->acc[turn];

        auto relative_index = [turn](int index) {
            return make_index(index / 24, index % 24 + 1, turn);
        };

        const int16_t* add0 = network.l1_weights[relative_index(dps.add[0])];
        const int16_t* sub0 = network.l1_weights[relative_index(dps.sub[0])];

        if (dps.type == ADD_SUB) {
            for (int i = 0; i < L1_SIZE; i++) {
                acc[i] = prev_acc[i] + add0[i] - sub0[i];
            }
        } else if (dps.type == ADD_SUB_SUB) {
            const int16_t* sub1 = network.l1_weights[relative_index(dps.sub[1])];
            for (int i = 0; i < L1_SIZE; i++) {
                acc[i] = prev_acc[i] + add0[i] - sub0[i] - sub1[i];
            }
        } else {
            const int16_t* add1 = network.l1_weights[relative_index(dps.add[1])];
            const int16_t* sub1 = network.l1_weights[relative_index(dps.sub[1])];
            for (int i = 0; i < L1_SIZE; i++) {
                acc[i] = prev_acc[i] + add0[i] + add1[i] - sub0[i] - sub1[i];
            }
        }
        accumulator->clean[turn] = true;
    }

    int evaluate_incremental(Accumulator* accumulators, int index, int turn) {
        int start = index;
        while (!accumulators[start].clean[turn]) {
            start--;
        }
        for (int i = start + 1; i <= index; i++) {
            update_accumulator(&accumulators[i], turn);
        }
        return evaluate_accumulator(accumulators[index].acc[turn]);
    }
}