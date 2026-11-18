package com.oraleval.hub.shard;

/**
 * 评分会话同库分表路由：分片键 = user_id，物理表 t_eval_session_{userId % 2}。
 * 生产可替换为 ShardingSphere，分片键与「禁止无分片键访问」原则不变。
 */
public final class EvalShardRouter {

    public static final int SHARD_COUNT = 2;

    private EvalShardRouter() {
    }

    public static String tableName(Long userId) {
        if (userId == null) {
            throw new IllegalArgumentException("分片键 userId 不能为空");
        }
        long shard = Math.floorMod(userId, SHARD_COUNT);
        return "t_eval_session_" + shard;
    }
}
