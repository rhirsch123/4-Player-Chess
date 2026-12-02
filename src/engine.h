#ifndef engine_hh
#define engine_hh

#include "move.h"
#include "position.h"
#include "types.h"
#include "nnue/nnue.h"

class Engine {
public:
    Engine();
    void init();

    float evaluation_base(Position& position);
    float evaluation_v1(Position& position);
    float evaluation_v2(Position& position);
    float evaluation_v3(Position& position);
    float evaluation_v4(Position& position);
    float evaluation(Position& position);
    void make_move(Position& position, Move move, int ply);
    void unmake_move(Position& position);

    float negamax(Position& position, int remaining_depth, int current_depth, float alpha, float beta);
    Move get_move(Position& position, SearchInfo info = SearchInfo());

    int acc_index;
    NNUE::Accumulator accumulators[MAX_DEPTH + 1];

    int total_nodes = 0;
    Move principal_move;
    bool stop_search = false;
    time_point search_deadline;
    int node_limit = 0;
};

#endif