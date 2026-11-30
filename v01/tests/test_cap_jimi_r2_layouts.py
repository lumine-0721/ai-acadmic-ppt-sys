"""R3 tests: four_card (group_count=4) and timeline (strictly ordered 3..5 steps) catalog, LS validation, rule fallback & compilation."""

from __future__ import annotations

import pytest

from pptv01.contracts import PageRole, PointGroup, SlidePage, SlideStatus
from pptv01.f_layout.catalog import CATALOG_LAYOUT_IDS, get_catalog_layout, load_catalog
from pptv01.f_layout.layouts import compile_layout, eligible_layouts_for_page
from pptv01.f_layout.select import (
    _default_slot_map_for_layout,
    is_ordered_step_groups,
    rule_select_layouts,
    validate_ls_response,
)
from pptv01.f_layout.validate import validate_page_geometry
from pptv01.h_qa.occupancy import score_occupancy
from pptv01.theme import ACADEMIC_DEFAULT_THEME


def _make_group_page(page_id: str, title: str, groups: list[tuple[str, list[str]]]) -> SlidePage:
    pts = [p for _, ps in groups for p in ps]
    return SlidePage(
        page_id=page_id,
        title=title,
        page_role=PageRole.content,
        headline=title,
        goal=f"展示 {title}",
        key_points=pts,
        groups=[PointGroup(heading=h, points=ps) for h, ps in groups],
        content_summary=f"{title} 摘要。",
        speaker_notes=f"{title} 讲者备注。",
        visual_intent="结构化卡片展示",
        status=SlideStatus.provisional,
    )


def test_r3_catalog_contains_10_layouts_including_four_card_and_timeline():
    cat = load_catalog()
    assert len(cat) == 10
    assert len(CATALOG_LAYOUT_IDS) == 10
    assert "four_card" in cat and "timeline" in cat
    assert cat["four_card"].group_count == 4
    assert cat["timeline"].group_count is None
    assert cat["timeline"].min_groups == 3 and cat["timeline"].max_groups == 5


@pytest.mark.parametrize(
    "headings,expected",
    [
        (["第一步：需求定义", "第二步：数据采集", "第三步：模型训练"], True),
        (["阶段一：基础调研", "阶段二：原型验证", "阶段三：临床试验", "阶段四：规范推广"], True),
        (["1. 样本清洗", "2. 特征提取", "3. 模型拟合", "4. 外部验证", "5. 临床部署"], True),
        (["Step 1: Collect", "Step 2: Clean", "Step 3: Train"], True),
        (["① 需求调研", "② 方案设计", "③ 试点部署"], True),
        # Unordered / parallel topics MUST be rejected
        (["架构设计", "性能评估", "工程落地"], False),
        (["成本控制", "安全合规", "用户体验", "生态建设"], False),
        # Out-of-order steps MUST be rejected
        (["第三步：验证", "第一步：准备", "第二步：执行"], False),
        # Too few or too many steps MUST be rejected
        (["第一步：开始", "第二步：结束"], False),
        ([f"步骤{i}" for i in range(1, 7)], False),
        # Mixed: one group missing step prefix MUST be rejected
        (["第一步：准备", "第二步：实施", "总结展望"], False),
    ],
)
def test_r3_is_ordered_step_groups_rules(headings: list[str], expected: bool):
    groups = [PointGroup(heading=h, points=["关键执行内容说明"]) for h in headings]
    assert is_ordered_step_groups(groups) is expected


def test_r3_four_card_rule_selection_ls_validation_and_compilation():
    page = _make_group_page(
        "S002",
        "四大核心评估维度并行对比",
        [
            ("准确性", ["诊断灵敏度达到 94.2%", "假阳性率控制在 3% 以内"]),
            ("泛化性", ["跨三家医院外部队列验证", "不同设备成像协议兼容"]),
            ("可解释性", ["热力图定位病灶区域", "输出结构化辅助决策依据"]),
            ("临床效率", ["单例阅片时间缩短 45%", "无缝对接医院 PACS 工作流"]),
        ],
    )
    elig = eligible_layouts_for_page(page, 1, 4, [])
    assert "four_card" in elig
    assert "timeline" not in elig

    res = rule_select_layouts([page], [[]])
    assert res.choices[0].layout_id == "four_card"

    spec = get_catalog_layout("four_card")
    entry = compile_layout(spec, res.choices[0].slot_map, ACADEMIC_DEFAULT_THEME, page=page)
    assert entry.layout_id == "four_card"
    assert validate_page_geometry(entry) == []
    cards = [e for e in entry.elements if e.element_id.startswith("bg_card_")]
    assert len(cards) == 4
    assert len({c.y_in for c in cards}) == 1 and len({c.h_in for c in cards}) == 1
    occ = score_occupancy(entry)
    assert occ.passed is True


def test_r3_timeline_accepted_for_ordered_steps_and_hard_rejected_for_unordered():
    ordered_page = _make_group_page(
        "S003",
        "多中心临床转化四阶段演进路线",
        [
            ("阶段一：队列构建", ["纳入 1200 例回顾性样本", "完成双盲金标准标注"]),
            ("阶段二：算法训练", ["多尺度特征提取与融合", "五折交叉验证稳定收敛"]),
            ("阶段三：前瞻验证", ["三家三甲医院前瞻入组", "对比主任医师诊断一致性"]),
            ("阶段四：临床部署", ["嵌入门诊影像审阅系统", "建立持续质量监控闭环"]),
        ],
    )
    unordered_page = _make_group_page(
        "S004",
        "系统架构三大并行模块",
        [
            ("数据治理模块", ["异构数据脱敏与标准化", "自动化质控规则校验"]),
            ("模型推理引擎", ["低延迟批处理调度", "多卡并行吞吐优化"]),
            ("临床交互界面", ["病灶高亮辅助阅片", "结构化报告一键导出"]),
        ],
    )

    # 1. Ordered page is eligible for timeline and selected by rule fallback
    assert "timeline" in eligible_layouts_for_page(ordered_page, 2, 5, [])
    res_ord = rule_select_layouts([ordered_page], [[]])
    assert res_ord.choices[0].layout_id == "timeline"

    # Compile 3, 4, and 5 ordered steps cleanly with timeline rail + valid geometry
    tl_spec = get_catalog_layout("timeline")
    for n_steps in (3, 4, 5):
        p_n = _make_group_page(
            f"S01{n_steps}",
            f"{n_steps} 步标准化研究流程",
            [(f"第{i}步：环节{i}", [f"步骤 {i} 核心任务执行与交付物验收"]) for i in range(1, n_steps + 1)],
        )
        smap = _default_slot_map_for_layout(p_n, tl_spec, [])
        entry = compile_layout(tl_spec, smap, ACADEMIC_DEFAULT_THEME, page=p_n)
        assert entry.layout_id == "timeline"
        assert validate_page_geometry(entry) == []
        assert any(e.element_id == "timeline_rail" for e in entry.elements)
        assert len([e for e in entry.elements if e.element_id.startswith("bg_card_")]) == n_steps

    # 2. Unordered page MUST NOT get timeline in eligibility, rule fallback, OR LS validator
    assert "timeline" not in eligible_layouts_for_page(unordered_page, 3, 5, [])
    res_unord = rule_select_layouts([unordered_page], [[]])
    assert res_unord.choices[0].layout_id == "three_card"

    bad_ls = [
        {
            "page_id": unordered_page.page_id,
            "layout_id": "timeline",
            "slot_map": _default_slot_map_for_layout(unordered_page, tl_spec, []),
            "reasoning": "强行把无序三模块选成 timeline（应被硬校验拒绝）。",
            "runner_up": "three_card",
        }
    ]
    with pytest.raises(ValueError) as ei:
        validate_ls_response(bad_ls, [unordered_page], [[]])
    msg = str(ei.value)
    assert "timeline" in msg and "ordered" in msg
