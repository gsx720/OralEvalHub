package com.oraleval.hub.domain;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

@Data
@TableName("t_package")
public class PackageProduct {
    @TableId(type = IdType.AUTO)
    private Long id;
    private String code;
    private String name;
    private Integer quotaAmount;
    private Integer priceCent;
    private Integer enabled;
}
