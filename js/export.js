/**
 * @discretion	: adapter for the jQuery bootstrap modal plugin.
 * @author    	: wandalong 
 * @email     	: hnxyhcwdl1003@163.com
 */
;(function($) {
	//数据导出(无弹窗)
	$.exportNoDialog = function(href,dcclbh, title, requestMap,colModel,gridId){
		if($("#statusModal").size() > 0){return;}
		if(!$.founded(dcclbh)){
			throw new Error("dcclbh 不能为空 !");
		}
		//初始化导出配置
		var initURL = _path + '/zftal/drdc/export_exportInitDcpz.html';
		var initRequestMap = {"dcclbh":dcclbh};
		//组装表头
		if(colModel && colModel.length > 0){
			var index = 0;
			for(var i=0;i<colModel.length;i++){
				var col = colModel[i];
				if($.trim(col.label).length>0&&$.trim(col.index).length>0&&col.hidden!=true){
					initRequestMap["colConfig["+index+"].zd"] = col.name;
					initRequestMap["colConfig["+index+"].zdmc"] = col.label;
					initRequestMap["colConfig["+index+"].xssx"] = index;
					index ++;
				}
			}
		}
		jQuery.ajaxSetup({async:false});
		$.post(initURL,initRequestMap);
		jQuery.ajaxSetup({async:true});
		
		//弹出初始化处理后的字段选择界面
		requestMap = requestMap||{};
		requestMap["dcclbh"] = dcclbh;
		let xsnrbt = $.founded(title) ? "1" : "0";
		requestMap["xsnrbt"] = xsnrbt;
		if("1" == xsnrbt){
			requestMap["nrbt"] = title;
		}
		if($.founded(gridId) && $(gridId).size() > 0 ){
			//排序字段
			var sortName = $(gridId).jqGrid("getGridParam","sortname");
			var sortOrder = $(gridId).jqGrid("getGridParam","sortorder");
			if($.defined(sortName)){
				requestMap["queryModel.sortName"] = sortName;
			}
			if($.defined(sortOrder)){
				requestMap["queryModel.sortOrder"] = sortOrder;
			}
		}
		$.buildForm("downForm",href,requestMap).submit();
	};
	

	
})(jQuery);
