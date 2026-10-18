package com.oraleval.hub.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.oraleval.hub.domain.OrderRecord;
import com.oraleval.hub.web.dto.OrderWithPackageVO;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;

@Mapper
public interface OrderRecordMapper extends BaseMapper<OrderRecord> {

    List<OrderWithPackageVO> selectMineWithPackage(@Param("userId") Long userId);
}
