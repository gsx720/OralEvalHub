# OralEval Hub · 智能口语评测中台

前后端分离的口语自动评测系统：Java 业务中台负责账号 / 套餐额度 / 会话履约，Python 多 Agent 负责分维评分，Vue3 提供操作界面。

**在线演示（阿里云）：**

- 前端：http://118.178.33.231:5173  
- 网关：http://118.178.33.231:8088  
- 业务：http://118.178.33.231:8080  
- Agent 文档：http://118.178.33.231:8090/docs  

演示账号：`demo` / `demo123`

## 架构

```mermaid
flowchart LR
  Web[Vue3 Web] --> GW[Spring Cloud Gateway]
  GW --> Biz[business-service]
  Biz --> MySQL[(MySQL)]
  Biz --> Redis[(Redis)]
  Biz --> Kafka[[Kafka]]
  Kafka --> Biz
  Biz -->|HTTP| Agent[agent-service<br/>Analyzer → Graders → Critic]
  Agent --> RAG[黄金样本 / RAG 知识库]
```

## 功能清单

- 注册登录（JWT），查看额度与订单看板
- 购买套餐增加测评次数
- 提交三部分口语转写，异步排队评分
- 查看 A / B1 / B2 / C 分维报告与会话状态
- 评分时可检索导师黄金样本（RAG）作为尺度参考

## 技术栈

| 层 | 技术 |
|----|------|
| 前端 | Vue3、Vue Router、Axios、Vite |
| 网关 | Spring Cloud Gateway |
| 业务 | Java 17、Spring Boot 3、MyBatis-Plus、JWT |
| 中间件 | MySQL、Redis、Kafka |
| 评分 | Python、FastAPI、Multi-Agent、多模型适配、Chroma RAG |
| 交付 | Docker Compose、阿里云 ECS |

## 本地快速启动

```bash
git clone https://github.com/gsx720/OralEvalHub.git
cd OralEvalHub
cp .env.example .env
docker compose up -d --build
```

本地默认端口：前端 `5173`、网关 `8088`、业务 `8080`、Agent `8090`。  
云上部署可参考 `docker-compose.cloud.yml`。

## 目录结构

```
OralEvalHub/
├── gateway-service/     # API 网关
├── business-service/    # 账号、订单、额度、会话、Kafka、补偿
├── agent-service/       # 多 Agent 评分引擎 + few-shot/RAG
├── web/                 # Vue3 前端
├── docs/                # 设计与项目说明
├── docker-compose.yml
├── docker-compose.cloud.yml
└── .env.example
```

## 可靠性设计亮点

- **Outbox**：扣次与入队同事务落库，提交后再投递，定时补偿防丢任务  
- **CAS 扣次**：乐观锁条件更新，防止额度超卖  
- **熔断降级**：Agent 连续失败开路；流水线阶段失败仍尽量出分  
- **会话分表**：按 `user_id` 路由评分会话表，降低大文本表压力  

## 项目背景

本仓库对应本科阶段参与的口语评测相关工作。其中 **Agent 评分部分**来自华教社与本科导师合作的方向：导师的人工评测作为**黄金样本**沉淀到知识库，经向量检索（RAG）在每次自动评分时作为尺度参考，帮助模型形成更贴近教学标准的判断逻辑；Java 中台侧补齐账号、套餐额度与测评履约链路，并完成阿里云部署联调。
