function n = structdiff(a, b, name)
% n = structdiff(a, b, name)
% Print every class/size difference between a (candidate) and b
% (reference), recursing into structs and cells. Returns the count.
if nargin < 3
    name = 'D';
end
n = 0;
if ~strcmp(class(a), class(b)) || ~isequal(size(a), size(b))
    if ~(isempty(a) && isempty(b) && isnumeric(a) && isnumeric(b))
        fprintf('%-50s %s %s  vs  %s %s\n', name, class(a), mat2str(size(a)), class(b), mat2str(size(b)));
        n = 1;
    end
    if ~strcmp(class(a), class(b))
        return
    end
end
if isstruct(b)
    fa = fieldnames(a);
    fb = fieldnames(b);
    for k = 1:numel(fb)
        if ~ismember(fb{k}, fa)
            fprintf('%-50s missing field\n', [name '.' fb{k}]);
            n = n + 1;
        end
    end
    for k = 1:numel(fa)
        if ~ismember(fa{k}, fb)
            fprintf('%-50s extra field\n', [name '.' fa{k}]);
            n = n + 1;
        end
    end
    if numel(a) ~= numel(b)
        return
    end
    for i = 1:numel(b)
        for k = 1:numel(fb)
            if ismember(fb{k}, fa)
                if numel(b) > 1
                    nm = sprintf('%s(%d).%s', name, i, fb{k});
                else
                    nm = [name '.' fb{k}];
                end
                n = n + structdiff(a(i).(fb{k}), b(i).(fb{k}), nm);
            end
        end
    end
elseif iscell(b) && numel(a) == numel(b)
    for i = 1:numel(b)
        n = n + structdiff(a{i}, b{i}, sprintf('%s{%d}', name, i));
    end
end
