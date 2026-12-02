#ifndef nnue_hh
#define nnue_hh

#include <string>
#include <cmath>
#include <cstring>
#include <cstdint>

#include "../types.h"
#include "../position.h"

#define INPUT_SIZE 196 * 24
#define L1_SIZE 256

#define SCALE 400
#define QA 255 // layer 1 quantization
#define QB 64 // output quantization

#define NNUE_PATH "nnue/nnue.bin"

class Position;

namespace NNUE {
    void init();

    static inline int make_index(int square, int piece, int turn) {
        int color = get_color(piece);
        int type = get_piece_type(piece);
        return square * 24 + ((color - turn + 4) % 4) * 6 + type;
    }

    struct Accumulator {
        alignas(64) int16_t acc[4][L1_SIZE];
        DirtyPieces dps;
        bool clean[4];
    };

    void reset_accumulator(Position& position, Accumulator& accumulator);
    void update_accumulator(Accumulator* accumulator, int turn);
    int evaluate(Position& position);
    int evaluate_incremental(Accumulator* accumulators, int index, int turn);
};

#endif