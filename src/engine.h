#ifndef engine_hh
#define engine_hh

#include "move.h"
#include "position.h"
#include "types.h"

class Engine {
public:
    Engine();
    void init();

    void make_move(Position& position, Move move, int ply);
    void unmake_move(Position& position);

    float negamax(Position& position, int remaining_depth, int current_depth, float alpha, float beta);
    Move get_move(Position& position, SearchInfo info = SearchInfo());

    int total_nodes = 0;
    Move principal_move;
    bool stop_search = false;
    time_point search_deadline;
    int node_limit = 0;
};

#endif
