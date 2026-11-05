function run_scenario(scenariofile, outfile)
% Replay a scenario (JSON list of GUI actions) on the original BasicGDIC
% and save the resulting guidata to OUTFILE (-v7 MAT).
%
% Interactive dialogs are replaced by the scripted stand-ins in
% matlab_reference/scripts/stubs; they are removed from the path again
% when this function returns.

here = fileparts(mfilename('fullpath'));
stubs = fullfile(here,'stubs');
src = original_dir();
sc = jsondecode(fileread(scenariofile));
if isfield(sc,'freemem')
    setappdata(0,'bgdic_freemem',sc.freemem);
else
    setappdata(0,'bgdic_freemem',[]);
end

work = tempname;
mkdir(work);
copyfile(fullfile(src,'basicgdic_defaults.ini'),work);
old = cd(work);
addpath(src);
before = findall(0,'type','figure');
basicgdic();
H = setdiff(findall(0,'type','figure'),before);
H = H(1);
addpath(stubs);
cleanup = onCleanup(@() finish(H, stubs, old));
bgdic_queue('reset');

actions = sc.actions;
if isstruct(actions)
    actions = num2cell(actions);
end
timing = zeros(numel(actions),1);
for k = 1:numel(actions)
    a = actions{k};
    t0 = tic;
    if isfield(a,'error') && a.error
        try
            do_action(H, a);
            bgdic_queue('log','error','');
        catch err
            bgdic_queue('log','error',err.message);
        end
    else
        try
            do_action(H, a);
        catch err
            if strcmp(err.identifier,'bgdic_queue:empty') || strcmp(err.identifier,'run_scenario:op')
                rethrow(err);
            end
            bgdic_queue('log','error',err.message);
        end
    end
    timing(k) = toc(t0);
    fprintf('[matlab] %2d %-16s %8.2f s\n',k,a.op,timing(k));
end

D = guidata(H);
D.gui = rmfield(D.gui, intersect(fieldnames(D.gui),{'waithandles'}));
messages = bgdic_queue('messages');
% Run details saved next to the program state. The variable is still
% called "oracle" inside the .mat file so existing result files stay readable.
oracle.matlab_version = version;
oracle.computer = computer;
oracle.timing = timing;
oracle.messages = messages;
oracle.ui = ui_state(H);
save(outfile,'D','oracle','-v7');
fprintf('[matlab] saved %s\n',outfile);
end

function finish(H, stubs, old)
if ishandle(H)
    delete(H);
end
rmpath(stubs);
setappdata(0,'bgdic_freemem',[]);
cd(old);
end

function do_action(H, a)
S = guihandles(H);
switch a.op
    case 'fileadd'
        names = cellstr(a.files);
        d = a.dir;
        if d(1) == '@'
            d = fullfile(fileparts(fileparts(fileparts(mfilename('fullpath')))), d(2:end));
        end
        bgdic_queue('push','uigetfile',{names(:)', [d filesep]});
        press(H,'fileadd');
    case 'set'
        h = S.(a.tag);
        h = h(1);
        if isfield(a,'string')
            set(h,'String',a.string);
        end
        if isfield(a,'value')
            set(h,'Value',a.value);
        end
        if isfield(a,'choice')
            set(h,'Value',find(strcmp(get(h,'String'),a.choice),1));
        end
        if isfield(a,'callback') && a.callback
            invoke(H,h);
        end
    case 'press'
        if isfield(a,'answers')
            bgdic_queue('push','inputdlgjn',cellstr(a.answers));
        end
        press(H,a.tag);
    case 'roi'
        bgdic_queue('push','selectarea',reshape(a.rect,2,2)');
        press(H,'roiset');
    case 'mask'
        h = S.masktool;
        set(h,'Value',find(strcmp(get(h,'String'),a.tool),1));
        if strncmp(a.tool,'spot',4)
            bgdic_queue('push','ginputjn',a.point(:)');
        elseif isfield(a,'curve')
            bgdic_queue('push','selectarea',{a.points, a.curve});
        else
            bgdic_queue('push','selectarea',{a.points});
        end
        press(H,['mask' a.mode]);
    case 'iguessaddauto'
        bgdic_queue('push','inputdlgjn',cellstr(a.answers));
        bgdic_queue('push','selectarea',reshape(a.rect,2,2)');
        press(H,'iguessaddauto');
    case 'iguessframe'
        set(S.iguessid,'String',num2str(a.frame));
        hs = S.iguessdelall;
        names = arrayfun(@(h) cbname(h), hs, 'UniformOutput', false);
        switch a.kind
            case 'zero',        fn = 'iguessframezero'; t = 'iguessdelone';
            case 'auto',        fn = 'iguessframeauto'; t = 'iguessdelbox';
            case 'interpolate', fn = 'iguessframeint';  t = 'iguessdelall';
        end
        if isfield(a,'answers')
            bgdic_queue('push','inputdlgjn',cellstr(a.answers));
        end
        hs = S.(t);
        for h = hs(:)'
            if strcmp(cbname(h),fn)
                invoke(H,h);
            end
        end
    case 'basis'
        lst = get(S.basislist,'String');
        while numel(lst) < a.id
            press(H,'basisnew');
            S = guihandles(H);
            lst = get(S.basislist,'String');
        end
        set(S.basislist,'Value',a.id);
        press(H,'basislist');
        S = guihandles(H);
        set(S.basistype,'Value',find(strcmp(get(S.basistype,'String'),a.type),1));
        press(H,'basistype');
        set(S.basisname,'String',a.name);
        set(S.basisboundary,'String',a.boundary);
        set(S.basisrows,'String',a.rows);
        set(S.basiscols,'String',a.cols);
        set(S.basisorder,'String',a.order);
        press(H,'basisdefine');
    case 'rescompute'
        set(S.resstraindef,'Value',find(strcmp(get(S.resstraindef,'String'),a.straindef),1));
        rescompute([],[],H);
    case 'cor2iguess'
        bgdic_queue('push','inputdlgjn',cellstr(a.answers));
        press(H,'cor2iguess');
    case 'callback'
        for h = reshape(S.(a.tag),1,[])
            if strcmp(cbname(h),a.fn)
                invoke(H,h);
            end
        end
    case 'fn'
        hs = findall(H,'Type','uicontrol');
        for h = hs(:)'
            cb = get(h,'Callback');
            if iscell(cb) && strcmp(func2str(cb{1}),a.fn)
                invoke(H,h);
                break
            end
        end
    case 'queue'
        v = a.value;
        if strcmp(a.kind,'inputdlgjn') || strcmp(a.kind,'questdlgjn')
            if ~iscell(v) && ~ischar(v), v = num2cell(v); end
            if ischar(v) && strcmp(a.kind,'inputdlgjn') && ~strcmp(v,'cancel'), v = {v}; end
        end
        bgdic_queue('push',a.kind,v);
    otherwise
        error('run_scenario:op','unknown op %s',a.op);
end
drawnow;
end

function ui = ui_state(H)
% String/Value/limits/colors of every tagged uicontrol (first of duplicates)
ui = struct();
hs = findall(H,'Type','uicontrol');
for h = flipud(hs(:))'
    t = get(h,'Tag');
    if isempty(t) || isfield(ui,t)
        continue
    end
    ui.(t) = struct('String',{get(h,'String')},'Value',get(h,'Value'), ...
        'Min',get(h,'Min'),'Max',get(h,'Max'),'Enable',get(h,'Enable'), ...
        'BackgroundColor',get(h,'BackgroundColor'),'SliderStep',get(h,'SliderStep'), ...
        'Visible',get(h,'Visible'));
end
end

function n = cbname(h)
cb = get(h,'Callback');
n = func2str(cb{1});
end

function press(H, tag)
S = guihandles(H);
h = S.(tag);
invoke(H,h(1));
end

function invoke(H, h)
cb = get(h,'Callback');
if iscell(cb)
    feval(cb{1}, h, [], cb{2:end});
elseif isa(cb,'function_handle')
    feval(cb, h, []);
end
end
