function dump_gui(outfile)
% Start the original BasicGDIC GUI and write every panel, control and axes
% (with pixel geometry relative to the figure) to a JSON file.

here = fileparts(mfilename('fullpath'));
src = bgdic_source();
addpath(src);
work = tempname;
mkdir(work);
copyfile(fullfile(src,'basicgdic_defaults.ini'),work);
old = cd(work);
cleanup = onCleanup(@() cd(old));

before = findall(0,'type','figure');
basicgdic();
H = setdiff(findall(0,'type','figure'),before);
H = H(1);
drawnow;

objs = [findall(H,'type','uipanel'); findall(H,'type','uicontrol'); findall(H,'type','axes')];
out = struct('figure',struct('position',getpixelposition(H),'name',get(H,'Name')),'objects',{{}});
items = cell(numel(objs),1);
for k = 1:numel(objs)
    h = objs(k);
    s = struct();
    s.type = get(h,'Type');
    s.tag = get(h,'Tag');
    s.pixel = getpixelposition(h,true);
    p = get(h,'Parent');
    s.parent = get(p,'Tag');
    s.parent_type = get(p,'Type');
    s.visible = get(h,'Visible');
    switch s.type
        case 'uipanel'
            s.title = get(h,'Title');
            s.fontsize = get(h,'FontSize');
            s.bg = get(h,'BackgroundColor');
        case 'uicontrol'
            s.style = get(h,'Style');
            s.string = get(h,'String');
            s.value = get(h,'Value');
            s.min = get(h,'Min');
            s.max = get(h,'Max');
            s.enable = get(h,'Enable');
            s.tooltip = get(h,'TooltipString');
            s.fontsize = get(h,'FontSize');
            s.fontweight = get(h,'FontWeight');
            s.fontname = get(h,'FontName');
            s.bg = get(h,'BackgroundColor');
            s.fg = get(h,'ForegroundColor');
            s.halign = get(h,'HorizontalAlignment');
            s.sliderstep = get(h,'SliderStep');
            cb = get(h,'Callback');
            if iscell(cb)
                s.callback = func2str(cb{1});
                extra = cb(3:end);
                s.callback_args = cellfun(@(a) a, extra, 'UniformOutput', false);
            elseif isa(cb,'function_handle')
                s.callback = func2str(cb);
                s.callback_args = {};
            else
                s.callback = char(cb);
                s.callback_args = {};
            end
        case 'axes'
            s.xlabel = get(get(h,'XLabel'),'String');
            s.ylabel = get(get(h,'YLabel'),'String');
            s.title = get(get(h,'Title'),'String');
    end
    items{k} = s;
end
out.objects = items;
D = guidata(H);
out.ini = D.gui.ini;
out.color = D.gui.color;
out.fontsize = D.gui.fontsize;
fid = fopen(outfile,'w');
fwrite(fid,jsonencode(out,'PrettyPrint',true));
fclose(fid);
delete(H);
fprintf('dumped %d objects to %s\n',numel(objs),outfile);
end
