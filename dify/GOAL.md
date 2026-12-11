# Dify WeChat customer service integration

Goal ID: goal_edce504a6e1f
Goal slug: dify-wechat-customer-service-integration

## Description
Connect GoGo customer service to the WeChat official account through Dify cloud, reusing the existing Dify setup instead of building a new webhook. The new 72-node app is live in plaintext mode with the Q&A knowledge base enabled and core models upgraded to DeepSeek pro, and guest simulation passed 9 of 13 scenarios. Remaining work is now a real-time overhaul: Dify will call the server's /search and /query live for prices, room availability and validity instead of a static product table, after fixing the broken intent node and the stale price that quoted product 50948384 at ¥1,260 instead of ¥999; the product-card distributor name stays 奇遇旅途—柑子.
