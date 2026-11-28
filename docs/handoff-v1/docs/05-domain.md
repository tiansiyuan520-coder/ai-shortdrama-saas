# 短剧领域模型

## 核心对象
Organization、Project、Episode、Script/ScriptVersion、SceneBlock、Dialogue、
Character/CharacterVersion/CostumeVariant、LocationScene/SceneVersion、Prop/PropVersion、
Storyboard/StoryboardFrame、Shot/ShotVersion、MediaAsset/MediaVersion、
PromptTemplate、GenerationRequest/Result、Timeline、ExportJob。

## 重要区分
Storyboard是分镜板/分镜序列；Shot是实际镜头单元。一个Shot可有多个分镜草图、图像候选、视频候选和最终素材。
不要将分镜和镜头混为一表。

## 一致性
角色身份主对象与外观版本分离；服装/时期用CostumeVariant；场景和道具同样版本化。
生成任务绑定所使用的资产版本，确保可追溯。

## 生成记录至少包含
tenant/project/episode、target type/id/version、provider/model/workflow version、
prompt/parameters/seed、输入资产、预估与实际成本、task/status/error、输出资产、创建人和时间。

## 流程
项目→导入故事→拆解→剧本版本→资产→场次/分镜→Shot→关键帧→视频候选→审核→配音字幕合成→导出。
所有业务表需tenant归属、时间戳、创建人；版本对象需version_no和parent_version_id。
