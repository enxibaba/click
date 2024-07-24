
# 项目描述 

- 插件服务软件，用来虚拟化浏览器对象，管理这些浏览器对象


### 注意事项

- 打包需要需要替换 selenium.webdriver 中的参数，替换方式： https://zhuanlan.zhihu.com/p/609820002
- selenium==3.14 的限制是因为 Server2012系统的支持限制
- pyinstaller -w -F -n plugin_service main.py

