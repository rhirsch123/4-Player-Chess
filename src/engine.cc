#include "engine.h"
#include "types.h"
#include "eval.h"
#include <cmath>
#include <algorithm>
#include <iostream>

Engine::Engine() {
    init();
}

void Engine::make_move(Position& position, Move move, int ply) {
    total_nodes++;
    position.make_move(move);
}

void Engine::unmake_move(Position& position) {
    position.pop();
}

float Engine::negamax(Position& position, int remaining_depth, int current_depth, float alpha, float beta) {
    // TODO: maybe don't check this every iteration, but probably note a very high priority, surely high resolution clock use rdtsc or smthn
    if (stop_search ||
        (node_limit > 0 && total_nodes >= node_limit) ||
        (search_deadline.time_since_epoch().count() > 0 &&
         std::chrono::high_resolution_clock::now() >= search_deadline)) {
        stop_search = true;
        return 0;
    }

    // FIXME: legal moves is also quite slow, and completely uncached for position
    MoveList moves;
    get_legal_moves(position, &moves);

    if (moves.size == 0) {
        // in check might be a bit slow, i suspect this code path is not hit very often though
        return position.in_check(position.turn) ? -MATE_SCORE + current_depth : 0;
    }

    if (remaining_depth == 0) {
        // FIXME: eval can be very slow, the non v0 ones, leading to worse performance
        return evaluation(position);
    }

    float best_score = -INF;
    Move best_move = moves.moves[0];

    for (Move move : moves) {
        make_move(position, move, current_depth);
        float score = -negamax(position, remaining_depth - 1, current_depth + 1, -beta, -alpha);
        unmake_move(position);

        if (stop_search) {
            return 0;
        }

        if (score > best_score) {
            best_score = score;
            best_move = move;
        }

        alpha = std::max(alpha, best_score);
        if (alpha >= beta) {
            break;
        }
    }

    if (current_depth == 0) {
        principal_move = best_move;
    }

    return best_score;
}

Move Engine::get_move(Position& position, SearchInfo info) {
    MoveList moves;
    get_legal_moves(position, &moves);

    if (moves.size == 0) {
        std::cout << "info depth 0 score "
                  << (position.in_check(position.turn) ? "mate 0" : "cp 0")
                  << " nodes 0" << std::endl;
        return Move();
    }

    total_nodes = 0;
    stop_search = false;
    node_limit = info.fixed_nodes ? info.nodes : 0;
    search_deadline = time_point();
    if (info.fixed_time) {
        int time_ms = std::max(info.movetime, 1);
        search_deadline = std::chrono::high_resolution_clock::now() + std::chrono::milliseconds(time_ms);
    } else if (info.timed_game) {
        int time_ms = info.time_left / 50 + info.increment;
        time_ms = std::max(time_ms, 1);
        search_deadline = std::chrono::high_resolution_clock::now() + std::chrono::milliseconds(time_ms);
    }
    principal_move = moves.moves[0];
    Move completed_move = principal_move;

    int max_depth = info.fixed_depth ? info.depth : 3;
    if (info.fixed_time || info.fixed_nodes || info.timed_game) {
        max_depth = MAX_DEPTH;
    }
    max_depth = std::max(1, std::min(max_depth, MAX_DEPTH));

    for (int depth = 1; depth <= max_depth; depth++) {
        float score = negamax(position, depth, 0, -INF, INF);
        if (stop_search) {
            break;
        }
        completed_move = principal_move;

        std::cout << "info depth " << depth << " score ";
        constexpr float mate_threshold = static_cast<float>(MATE_SCORE - MAX_DEPTH);
        if (score >= mate_threshold) {
            std::cout << "mate " << (MATE_SCORE - static_cast<int>(std::lround(score)) + 1) / 2;
        } else if (score <= -mate_threshold) {
            std::cout << "mate " << -(MATE_SCORE + static_cast<int>(std::lround(score))) / 2;
        } else {
            std::cout << "cp " << std::lround(score);
        }
        std::cout << " nodes " << total_nodes << std::endl;
    }

    return completed_move;
}

void Engine::init() {
    total_nodes = 0;
}
