# C 编码对齐规则

- 允许合理使用 `goto`：用于错误清理（前向跳转到函数尾部的 `cleanup`/`err` 标签）与跳出深层嵌套。
- 单例状态或成组的文件级 `static` 变量，统一收拢为匿名结构体实例 `s_ctx`，并按职责合理分组：

    ```c
    static struct {
        struct {
            uint32_t baudrate;
            uint8_t  addr;
        } cfg;

        struct {
            bool     ready;
            uint32_t tick;
        } state;
    } s_ctx;
    ```
